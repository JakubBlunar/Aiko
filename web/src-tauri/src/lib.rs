//! Aiko desktop shell — Tauri 2 wiring.
//!
//! Two windows are declared in [`tauri.conf.json`]: `main` (full SPA at `/`)
//! and `persona` (minimal HUD at `index.html#/persona`, transparent +
//! frameless + always-on-top, hidden on launch). The persona window opens
//! either from the main window's top-bar button or from the system-tray
//! icon menu.
//!
//! All commands defined here are pure window-management shims; the actual
//! application state lives in the external Python backend that the
//! webviews connect to over WebSocket. See `docs/tauri-shell.md` for the
//! full architecture rationale.

mod activity;

struct TrayPresence(MenuItem<tauri::Wry>);

fn presence_label(present: Option<bool>, away: bool) -> &'static str {
    match (present, away) {
        (None, _) => "Presence unavailable",
        (Some(_), true) => "Away — resume automatic presence",
        (Some(true), false) => "Here — set myself away",
        (Some(false), false) => "Away automatically — stay away",
    }
}

#[tauri::command]
fn set_tray_presence(
    state: tauri::State<'_, TrayPresence>,
    present: Option<bool>,
    away: bool,
) -> Result<(), String> {
    state.0.set_text(presence_label(present, away)).map_err(|e| e.to_string())?;
    state.0.set_enabled(present.is_some()).map_err(|e| e.to_string())
}

#[cfg(target_os = "macos")]
use std::path::PathBuf;
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

use tauri::{
    menu::{Menu, MenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    AppHandle, Emitter, LogicalPosition, LogicalSize, Manager, WindowEvent,
};

const MAIN_LABEL: &str = "main";
const PERSONA_LABEL: &str = "persona";

/// Defaults for the persona window's logical geometry. Mirrors
/// ``tauri.conf.json``; if the conf entry ever drifts, both values
/// have to move together (we don't read the manifest at runtime
/// because it isn't exposed via a stable API). Used by
/// :func:`reset_persona_window_position` so the user can recover
/// from "I dragged it offscreen" without rooting around in the
/// plugin's saved-state file.
const PERSONA_DEFAULT_W: f64 = 320.0;
const PERSONA_DEFAULT_H: f64 = 480.0;

/// Where the FastAPI backend listens. Mirrors ``config/default.json`` and
/// the dev-mode Vite proxy targets.
const BACKEND_HEALTH_URL: &str = "http://127.0.0.1:6275/api/health";

/// Total time the sidecar waits for the backend to answer before
/// surfacing a "couldn't start" error. Generous because cold-starting the
/// venv + importing the ML stack on a busy laptop takes ~10-15 s.
const BACKEND_BOOT_TIMEOUT: Duration = Duration::from_secs(25);

/// Event name fired whenever the persona window's visibility changes.
/// Payload is a single ``bool`` (``true`` = now visible). Listened to
/// in the main window's React tree so it can hide the redundant avatar
/// rail when Aiko has been popped out into the floating window.
const PERSONA_VISIBILITY_EVENT: &str = "persona-visibility";

/// Event fired *immediately* before the main window is hidden via the
/// X-button close path. The React side of the main webview listens for
/// it (see ``usePresenceReporter.ts``) and synchronously emits a
/// ``presence:false`` WS frame, bypassing the 500 ms debounce that
/// would otherwise lose the race against Windows webview throttling.
/// Without this, the timeline is:
///   1. user clicks X
///   2. ``tauri://blur`` fires -> debounce arms (500 ms)
///   3. ``main.hide()`` runs -> Chromium freezes the timer queue
///   4. typed-proactive timer fires while ``_user_present`` is still
///      ``True`` (last-known-good value).
/// The event lets step 2 send the frame inline so step 3's freeze is
/// harmless.
const PRESENCE_HIDE_EVENT: &str = "presence-hide";

/// Event fired to a *specific* window whenever we show or hide it via
/// any of the tray / top-bar / close-button paths. Payload is a single
/// ``bool`` (``true`` = the window is now visible). The React side
/// (see ``useWindowVisible.ts``) uses this to suspend the avatar's
/// per-frame work — the Pixi render loop, the Live2D model update, the
/// AvatarEngine RAF loops, and the global cursor poll — while the
/// window sits hidden in the tray. Without it those loops keep burning
/// CPU/GPU in the still-alive (but invisible) webview, because a
/// Windows ``ShowWindow(SW_HIDE)`` doesn't reliably transition the
/// WebView2 page to the throttled "hidden" visibility state the way an
/// OS minimise / occlusion does.
const WINDOW_VISIBILITY_EVENT: &str = "window-visibility";

// ── Internal helpers ────────────────────────────────────────────────────

/// Emit the per-window visibility event to a single window label. Kept
/// as a one-liner helper so every show/hide site funnels through the
/// same call and can't forget to notify the webview.
fn emit_window_visibility(app: &AppHandle, label: &str, visible: bool) {
    if let Err(err) = app.emit_to(label, WINDOW_VISIBILITY_EVENT, visible) {
        eprintln!("[aiko] failed to emit window-visibility to {label}: {err}");
    }
}

/// Show + focus the persona window AND emit the visibility event so the
/// main window (or any other listener) can react. Centralised so the
/// tray menu, the top-bar invoke, and the explicit close-button hide
/// all funnel through the same notification path.
fn show_persona_window(app: &AppHandle) {
    if let Some(window) = app.get_webview_window(PERSONA_LABEL) {
        let _ = window.show();
        let _ = window.set_focus();
        let _ = app.emit(PERSONA_VISIBILITY_EVENT, true);
        emit_window_visibility(app, PERSONA_LABEL, true);
    }
}

/// Hide (NOT destroy) the persona window so reopening it from the tray or
/// the main window's top-bar button is instant. The webview keeps its WS
/// connection alive in the background — that's intentional, the persona
/// rejoins state-in-progress instead of replaying `hello`.
fn hide_persona_window(app: &AppHandle) {
    if let Some(window) = app.get_webview_window(PERSONA_LABEL) {
        let _ = window.hide();
        let _ = app.emit(PERSONA_VISIBILITY_EVENT, false);
        emit_window_visibility(app, PERSONA_LABEL, false);
    }
}

// ── Window-management commands ──────────────────────────────────────────

#[tauri::command]
fn open_persona(app: AppHandle) {
    show_persona_window(&app);
}

#[tauri::command]
fn close_persona(app: AppHandle) {
    hide_persona_window(&app);
}

/// Synchronous probe used by the main window on mount to seed its
/// initial "is the persona window visible right now?" state, before the
/// first ``persona-visibility`` event lands.
#[tauri::command]
fn is_persona_visible(app: AppHandle) -> bool {
    app.get_webview_window(PERSONA_LABEL)
        .and_then(|w| w.is_visible().ok())
        .unwrap_or(false)
}

/// Snap the persona window back to its default size and a centered
/// position. Called from the settings drawer's "Reset window
/// position" button so the user can recover from accidentally
/// dragging the persona offscreen (or onto a now-disconnected
/// monitor) without manually editing the plugin's saved-state file.
///
/// Centering is done against the window's *current* monitor: with
/// multi-monitor setups, this means the window pops back to the
/// middle of whichever screen it's currently on. If we can't
/// resolve a monitor (rare; mostly on freshly-spawned hidden
/// windows) we fall back to (0, 0) which is good enough -- the
/// user is invoking this *because* they want it visible, so the
/// next-frame ``show()`` will land somewhere recoverable.
#[tauri::command]
fn reset_persona_window_position(app: AppHandle) -> Result<(), String> {
    let window = app
        .get_webview_window(PERSONA_LABEL)
        .ok_or_else(|| "persona window not found".to_string())?;
    window
        .set_size(LogicalSize::new(PERSONA_DEFAULT_W, PERSONA_DEFAULT_H))
        .map_err(|err| err.to_string())?;
    let monitor = window
        .current_monitor()
        .ok()
        .flatten()
        .or_else(|| window.primary_monitor().ok().flatten());
    let position = if let Some(monitor) = monitor {
        let scale = monitor.scale_factor();
        let mon_pos = monitor.position();
        let mon_size = monitor.size();
        let logical_w = mon_size.width as f64 / scale;
        let logical_h = mon_size.height as f64 / scale;
        let logical_x = mon_pos.x as f64 / scale;
        let logical_y = mon_pos.y as f64 / scale;
        LogicalPosition::new(
            logical_x + (logical_w - PERSONA_DEFAULT_W) / 2.0,
            logical_y + (logical_h - PERSONA_DEFAULT_H) / 2.0,
        )
    } else {
        LogicalPosition::new(0.0, 0.0)
    };
    window
        .set_position(position)
        .map_err(|err| err.to_string())
}

/// Toggle whether the persona window floats above other apps. Mirrors the
/// settings-drawer checkbox.
#[tauri::command]
fn set_persona_always_on_top(app: AppHandle, on_top: bool) -> Result<(), String> {
    let window = app
        .get_webview_window(PERSONA_LABEL)
        .ok_or_else(|| "persona window not found".to_string())?;
    window
        .set_always_on_top(on_top)
        .map_err(|err| err.to_string())
}

// ── Activity awareness ──────────────────────────────────────────────────

/// Push collector config from the webview. The collector does not read
/// ``user.json``; JS forwards the settings GET/PATCH result. Disabled
/// (the default) means the background thread skips OS reads.
#[tauri::command]
fn set_activity_collector_config(
    handle: tauri::State<activity::CollectorHandle>,
    enabled: bool,
    title_allowlist: Vec<String>,
) {
    handle.set_config(enabled, title_allowlist);
}

/// C7: ask the collector thread for a forced sample. Returns immediately;
/// the sample arrives on ``activity://sample`` with ``request_id`` set.
/// Never polls OS APIs on this thread.
#[tauri::command]
fn request_activity_snapshot(
    handle: tauri::State<activity::CollectorHandle>,
    request_id: String,
) {
    handle.request_snapshot(request_id);
}

/// Fallback for the settings-drawer readout when no envelope has
/// arrived yet. Live reporting uses the collector push path, not this.
/// Still app-name only — titles ride the envelope + allowlist. See
/// ``docs/presence-and-activity.md``.
#[tauri::command]
fn get_active_app() -> Result<Option<String>, String> {
    match active_win_pos_rs::get_active_window() {
        Ok(window) => {
            let name = window.app_name.trim().to_string();
            if name.is_empty() {
                Ok(None)
            } else {
                Ok(Some(name))
            }
        }
        Err(_) => Ok(None),
    }
}

// ── Backend sidecar ─────────────────────────────────────────────────────

/// Poll the backend's health endpoint with a short HTTP HEAD-style GET.
/// Returns ``true`` as soon as we get any 2xx response; treats every
/// other outcome (connection refused, timeout, non-2xx) as "not ready".
fn backend_is_up() -> bool {
    // We avoid pulling in reqwest just for this — a one-shot
    // ``curl --fail --max-time`` is plenty and is always present on
    // macOS. ``--silent`` keeps the log clean.
    Command::new("curl")
        .args([
            "--silent",
            "--fail",
            "--max-time",
            "1",
            BACKEND_HEALTH_URL,
        ])
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .map(|s| s.success())
        .unwrap_or(false)
}

/// Resolve the macOS-style ``$HOME/Library/Application Support/Aiko`` path.
///
/// Only the macOS sidecar spawn path consumes this helper; gating it
/// behind ``#[cfg(target_os = "macos")]`` keeps Windows / Linux builds
/// from generating a dead-code warning.
#[cfg(target_os = "macos")]
fn aiko_support_dir() -> Option<PathBuf> {
    let home = std::env::var_os("HOME")?;
    let mut p = PathBuf::from(home);
    p.push("Library");
    p.push("Application Support");
    p.push("Aiko");
    Some(p)
}

/// Spawn the Python backend as a detached child. Errors bubble up to
/// ``ensure_backend_running`` which forwards them to the frontend so the
/// React side can show a real "couldn't launch the backend" message
/// instead of a silent WS-connect failure.
#[cfg(target_os = "macos")]
fn spawn_backend_sidecar() -> Result<(), String> {
    let support = aiko_support_dir()
        .ok_or_else(|| "could not resolve Application Support directory".to_string())?;

    let script = support.join("scripts").join("macos-start-backend.sh");
    let fallback_script = std::env::current_exe()
        .ok()
        .and_then(|exe| exe.parent().map(|p| p.to_path_buf()))
        .map(|p| p.join("scripts/macos-start-backend.sh"));

    let chosen = if script.exists() {
        script
    } else if let Some(fb) = fallback_script.filter(|p| p.exists()) {
        fb
    } else {
        return Err(format!(
            "backend sidecar script not found at {:?}",
            script
        ));
    };

    Command::new("/bin/bash")
        .arg(chosen)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|err| format!("failed to spawn backend sidecar: {err}"))?;
    Ok(())
}

#[cfg(not(target_os = "macos"))]
fn spawn_backend_sidecar() -> Result<(), String> {
    // On other platforms the assumption is that the developer runs
    // ``python -m app.web`` themselves (the historical workflow). We
    // still expose the command so the JS bootstrap gate works
    // identically, it just doesn't try to spawn anything.
    Ok(())
}

/// Frontend-facing bootstrap gate. Returns ``Ok(())`` once the backend
/// answers ``/api/health`` (whether it was already running or this call
/// just started it), or ``Err`` with a clear message after the boot
/// timeout. The React side calls this before connecting the WS.
#[tauri::command]
async fn ensure_backend_running() -> Result<(), String> {
    if backend_is_up() {
        return Ok(());
    }
    spawn_backend_sidecar()?;
    let deadline = Instant::now() + BACKEND_BOOT_TIMEOUT;
    loop {
        if backend_is_up() {
            return Ok(());
        }
        if Instant::now() >= deadline {
            #[cfg(target_os = "macos")]
            let hint = "Check ~/Library/Application Support/Aiko/logs/backend.log.";
            #[cfg(not(target_os = "macos"))]
            let hint = "Check the backend terminal and data/app.log in the Aiko project.";
            return Err(format!(
                "Aiko backend did not answer {BACKEND_HEALTH_URL} within {}s. \
                 {hint}",
                BACKEND_BOOT_TIMEOUT.as_secs()
            ));
        }
        std::thread::sleep(Duration::from_millis(500));
    }
}

// ── Setup ───────────────────────────────────────────────────────────────

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .invoke_handler(tauri::generate_handler![
            open_persona,
            close_persona,
            is_persona_visible,
            set_tray_presence,
            reset_persona_window_position,
            set_persona_always_on_top,
            get_active_app,
            set_activity_collector_config,
            request_activity_snapshot,
            ensure_backend_running,
        ])
        .setup(|app| {
            // Persist position + size for every window across launches.
            // Default ``StateFlags`` also restore maximized + fullscreen
            // states; we deliberately keep it down to POSITION + SIZE so
            // the persona window doesn't accidentally come back
            // maximized after the user used the OS shortcut once. Gated
            // behind ``cfg(desktop)`` because the plugin doesn't apply
            // to mobile (and the dependency is gated similarly in
            // ``Cargo.toml``).
            #[cfg(desktop)]
            {
                use tauri_plugin_window_state::{Builder as WindowStateBuilder, StateFlags};
                app.handle().plugin(
                    WindowStateBuilder::default()
                        .with_state_flags(StateFlags::POSITION | StateFlags::SIZE)
                        .build(),
                )?;
            }
            install_tray(app.handle())?;
            wire_main_close_to_hide(app.handle());
            wire_persona_close_to_hide(app.handle());
            let collector = activity::start(app.handle().clone());
            app.manage(collector);
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("error while running aiko desktop shell");
}

/// Build the system-tray icon + menu. The menu mirrors what the user can
/// already do from inside the main window (open / close persona) plus a
/// proper Quit entry that exits the entire app.
///
/// On Windows in particular, omitting an explicit ``.icon(...)`` call
/// leaves the tray slot registered but invisible -- the menu still pops
/// on right-click but the user can't see the icon to find it. We feed
/// the bundled window icon (the same one the installer / taskbar use)
/// so the tray glyph is always present, and stamp a stderr log line
/// either way so a future "no icon" report can be diagnosed from the
/// terminal output.
fn install_tray(app: &AppHandle) -> tauri::Result<()> {
    let presence = MenuItem::with_id(app, "presence", "Presence unavailable", false, None::<&str>)?;
    app.manage(TrayPresence(presence.clone()));
    let show_main = MenuItem::with_id(app, "show_main", "Show main window", true, None::<&str>)?;
    let show_persona = MenuItem::with_id(
        app,
        "show_persona",
        "Show persona window",
        true,
        None::<&str>,
    )?;
    let hide_persona = MenuItem::with_id(
        app,
        "hide_persona",
        "Hide persona window",
        true,
        None::<&str>,
    )?;
    let reset_main = MenuItem::with_id(
        app,
        "reset_main",
        "Bring main window to this display",
        true,
        None::<&str>,
    )?;
    let reset_persona = MenuItem::with_id(
        app,
        "reset_persona",
        "Bring persona to this display",
        true,
        None::<&str>,
    )?;
    let separator = MenuItem::with_id(app, "separator", "—", false, None::<&str>)?;
    let quit = MenuItem::with_id(app, "quit", "Quit Aiko", true, None::<&str>)?;
    let menu = Menu::with_items(
        app,
        &[
            &show_main,
            &show_persona,
            &hide_persona,
            &reset_main,
            &reset_persona,
            &presence,
            &separator,
            &quit,
        ],
    )?;

    let icon = app
        .default_window_icon()
        .ok_or_else(|| {
            eprintln!(
                "[aiko-tray] default window icon missing -- did the bundle config drop it?",
            );
            tauri::Error::AssetNotFound("default window icon".into())
        })?
        .clone();

    let _tray = TrayIconBuilder::with_id("aiko-tray")
        .icon(icon)
        .tooltip("Aiko")
        .menu(&menu)
        .on_menu_event(|app, event| match event.id.as_ref() {
            "presence" => {
                let _ = app.emit_to(MAIN_LABEL, "tray-presence-toggle", ());
            }
            "show_main" => {
                if let Some(window) = app.get_webview_window(MAIN_LABEL) {
                    let _ = window.show();
                    let _ = window.set_focus();
                    emit_window_visibility(app, MAIN_LABEL, true);
                }
            }
            "show_persona" => {
                show_persona_window(app);
            }
            "reset_main" | "reset_persona" => {
                let label = if event.id.as_ref() == "reset_main" {
                    MAIN_LABEL
                } else {
                    PERSONA_LABEL
                };
                if let Err(err) = recover_window(app, label) {
                    eprintln!("[aiko-tray] could not recover {label}: {err}");
                }
            }
            "hide_persona" => {
                hide_persona_window(app);
            }
            "quit" => {
                app.exit(0);
            }
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            // Left-click on the tray toggles the main window's visibility —
            // a familiar shortcut on every desktop OS.
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                let app = tray.app_handle();
                if let Some(window) = app.get_webview_window(MAIN_LABEL) {
                    if window.is_visible().unwrap_or(false) {
                        let _ = window.hide();
                        emit_window_visibility(app, MAIN_LABEL, false);
                    } else {
                        let _ = window.show();
                        let _ = window.set_focus();
                        emit_window_visibility(app, MAIN_LABEL, true);
                    }
                }
            }
        })
        .build(app)?;
    eprintln!("[aiko-tray] tray icon installed");
    Ok(())
}

// Both the pointer and the monitor work area use physical desktop coordinates.
fn centered_axis(origin: i32, available: u32, length: u32) -> i32 {
    origin.saturating_add((available.saturating_sub(length) / 2) as i32)
}

fn recover_window(app: &AppHandle, label: &str) -> tauri::Result<()> {
    let Some(window) = app.get_webview_window(label) else {
        return Ok(());
    };
    let pointer_monitor = window
        .cursor_position()
        .ok()
        .and_then(|pos| window.monitor_from_point(pos.x, pos.y).ok().flatten());
    let monitor = pointer_monitor.or_else(|| window.primary_monitor().ok().flatten());
    if let Some(monitor) = monitor {
        window.unminimize()?;
        if window.is_fullscreen()? {
            window.set_fullscreen(false)?;
        }
        if window.is_maximized()? {
            window.unmaximize()?;
        }
        let area = monitor.work_area();
        let size = window.outer_size()?;
        window.set_position(tauri::PhysicalPosition::new(
            centered_axis(area.position.x, area.size.width, size.width),
            centered_axis(area.position.y, area.size.height, size.height),
        ))?;
    }
    window.show()?;
    window.set_focus()?;
    if label == PERSONA_LABEL {
        app.emit(PERSONA_VISIBILITY_EVENT, true)?;
    }
    emit_window_visibility(app, label, true);
    Ok(())
}

#[cfg(test)]
mod recovery_tests {
    #[test]
    fn tray_presence_distinguishes_disconnection_manual_away_and_focus() {
        use super::presence_label;
        assert_eq!(presence_label(None, true), "Presence unavailable");
        assert_eq!(presence_label(Some(false), true), "Away — resume automatic presence");
        assert_eq!(presence_label(Some(false), false), "Away automatically — stay away");
        assert_eq!(presence_label(Some(true), false), "Here — set myself away");
    }

    #[test]
    fn centers_in_the_selected_work_area_in_physical_pixels() {
        use super::centered_axis;
        assert_eq!(centered_axis(-1920, 1920, 800), -1360);
        assert_eq!(centered_axis(40, 1080, 480), 340);
        assert_eq!(centered_axis(-1200, 1200, 1600), -1200);
    }
}

/// Intercept the persona window's close button so the X icon hides the
/// window instead of destroying it. Both the main window
/// (:func:`wire_main_close_to_hide`) and the persona window funnel
/// through the same emit path the tray + top-bar commands use, so the
/// main window's UI flips back to "show avatar inline" without any
/// other plumbing.
fn wire_persona_close_to_hide(app: &AppHandle) {
    if let Some(persona) = app.get_webview_window(PERSONA_LABEL) {
        let app_clone = app.clone();
        persona.on_window_event(move |event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                hide_persona_window(&app_clone);
            }
        });
    }
}

/// Intercept the main window's close button so the X icon hides the
/// window instead of destroying it. Closing-to-tray is the standard
/// pattern for a tray-bearing app and -- more importantly -- it
/// avoids ``PostMessage failed; ... 0x80070578 (Invalid window
/// handle)`` errors on Windows: the default close path destroys the
/// HWND while the tray and its background tasks still hold references
/// to it. Subsequent tray clicks then fire ``PostMessage`` against the
/// stale handle and Windows logs the error to stderr. Hiding instead
/// of destroying keeps the HWND valid for the lifetime of the
/// process; the user can re-open from the tray (left click on the
/// icon, or "Show main window" in the menu) and quit deliberately
/// via the tray's "Quit Aiko" entry.
fn wire_main_close_to_hide(app: &AppHandle) {
    if let Some(main) = app.get_webview_window(MAIN_LABEL) {
        let main_clone = main.clone();
        let app_clone = app.clone();
        main.on_window_event(move |event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                // Tell the React tree it has one synchronous shot to
                // flush ``presence:false`` over the WS *before* the
                // OS hides the webview and Chromium freezes any
                // pending debounce timers. ``emit_to`` targets just
                // the main window so the persona window's reporter
                // (which is still alive and visible) doesn't also
                // overwrite its own state.
                if let Err(err) = app_clone.emit_to(MAIN_LABEL, PRESENCE_HIDE_EVENT, ()) {
                    eprintln!("[aiko] failed to emit presence-hide: {err}");
                }
                let _ = main_clone.hide();
                emit_window_visibility(&app_clone, MAIN_LABEL, false);
            }
        });
    }
}
