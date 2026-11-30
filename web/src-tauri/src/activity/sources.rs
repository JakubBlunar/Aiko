//! v1 cheap sources: foreground app, OS idle, session lock.
//!
//! Windows implements idle (`GetLastInputInfo`) and lock
//! (`OpenInputDesktop`). macOS / Linux keep foreground via
//! `active-win-pos-rs` and degrade idle/lock to absent, the same way
//! Wayland already degrades the app name to `None`.

use super::envelope::{
    app_on_allowlist, hash_surface_id, normalise_app_name, Envelope, Isolation, Subject, Tier,
};
use super::source::{ActivitySource, TickContext};
use std::time::{Duration, Instant};

const IDLE_THRESHOLD_MS: u64 = 60_000;
const FOCUS_CHECKPOINT: Duration = Duration::from_secs(30);
const MAX_POLL_GAP: Duration = Duration::from_secs(3);

pub(super) fn sample_context(allowlist: &[String]) -> TickContext<'_> {
    TickContext {
        allowlist,
        idle: os_idle_ms().map(|ms| ms >= IDLE_THRESHOLD_MS),
        locked: os_session_locked(),
    }
}

pub fn cheap_sources() -> Vec<Box<dyn ActivitySource>> {
    vec![
        Box::new(LockSource::default()),
        Box::new(IdleSource::default()),
        Box::new(ForegroundSource::default()),
    ]
}

#[derive(Default)]
struct ForegroundSource {
    last_subject: Option<Subject>,
    last_poll: Option<Instant>,
    last_emit: Option<(Instant, String)>,
}

impl ForegroundSource {
    fn poll(&mut self, ctx: &TickContext<'_>, forced: bool) -> Option<Envelope> {
        if ctx.locked == Some(true) || ctx.idle == Some(true) {
            self.reset();
            return None;
        }
        let active = ctx.idle == Some(false) && ctx.locked == Some(false);
        self.observe(current_foreground(ctx), active, Instant::now(), forced)
    }

    fn observe(
        &mut self,
        subject: Subject,
        active: bool,
        now: Instant,
        forced: bool,
    ) -> Option<Envelope> {
        let observed = active && subject.app.is_some() && subject.surface_id.is_some();
        let continuous = observed
            && self
                .last_poll
                .is_some_and(|last| now - last <= MAX_POLL_GAP)
            && self.last_subject.as_ref().is_some_and(|last| {
                last.app == subject.app && last.surface_id == subject.surface_id
            });
        let changed = self.last_subject.as_ref() != Some(&subject);
        self.last_poll = observed.then_some(now);
        self.last_subject = Some(subject.clone());
        let previous = self.last_emit.as_ref().filter(|_| continuous);
        let due = observed && previous.is_none_or(|(last, _)| now - *last >= FOCUS_CHECKPOINT);
        if !changed && !forced && !due {
            return None;
        }
        let kind = if !changed && previous.is_some() {
            "focus_continued"
        } else {
            "focus"
        };
        let payload = serde_json::json!({ "previous_focus_at": previous.map(|(_, at)| at) });
        let sample = Envelope::new("foreground", Tier::Cheap, kind, subject, payload);
        self.last_emit = observed.then(|| (now, sample.at.clone()));
        Some(sample)
    }
}

impl ActivitySource for ForegroundSource {
    fn name(&self) -> &'static str {
        "foreground"
    }
    fn tier(&self) -> Tier {
        Tier::Cheap
    }
    fn isolation(&self) -> Isolation {
        Isolation::Shared
    }

    fn tick(&mut self, ctx: &TickContext<'_>) -> Option<Envelope> {
        self.poll(ctx, false)
    }

    fn snapshot(&mut self, ctx: &TickContext<'_>) -> Option<Envelope> {
        self.poll(ctx, true)
    }

    fn reset(&mut self) {
        *self = Self::default();
    }
}

struct ForegroundRead {
    app: Option<String>,
    title: Option<String>,
    surface_id: Option<String>,
}

fn read_foreground() -> Option<ForegroundRead> {
    match active_win_pos_rs::get_active_window() {
        Ok(window) => {
            let app = normalise_app_name(&window.app_name);
            let title_raw = window.title.trim();
            let title = if title_raw.is_empty() {
                None
            } else {
                Some(title_raw.to_string())
            };
            Some(ForegroundRead {
                app,
                title,
                surface_id: hash_surface_id(&window.window_id),
            })
        }
        Err(_) => None,
    }
}

fn current_foreground(ctx: &TickContext<'_>) -> Subject {
    let mut subject = match read_foreground() {
        Some(s) => Subject {
            app: s.app,
            title: s.title,
            surface_id: s.surface_id,
        },
        None => Subject {
            app: None,
            title: None,
            surface_id: None,
        },
    };
    if let Some(app) = subject.app.as_deref() {
        if !app_on_allowlist(app, ctx.allowlist) {
            subject.title = None;
        }
    } else {
        subject.title = None;
    }
    subject
}

#[derive(Default)]
struct IdleSource {
    last_idle: Option<bool>,
}

impl ActivitySource for IdleSource {
    fn name(&self) -> &'static str {
        "idle"
    }
    fn tier(&self) -> Tier {
        Tier::Cheap
    }

    fn tick(&mut self, ctx: &TickContext<'_>) -> Option<Envelope> {
        if ctx.locked == Some(true) {
            self.reset();
            return None;
        }
        let Some(is_idle) = ctx.idle else {
            return None;
        };
        if self.last_idle == Some(is_idle) {
            return None;
        }
        self.last_idle = Some(is_idle);
        if !is_idle {
            // Return-from-idle is a foreground focus event. Only the
            // crossing *into* idle is this source's signal.
            return None;
        }
        Some(Envelope::new(
            "idle",
            Tier::Cheap,
            "idle",
            Subject {
                app: None,
                title: None,
                surface_id: None,
            },
            serde_json::json!({ "idle": true }),
        ))
    }

    fn snapshot(&mut self, ctx: &TickContext<'_>) -> Option<Envelope> {
        if ctx.locked == Some(true) || ctx.idle != Some(true) {
            return None;
        }
        Some(Envelope::new(
            "idle",
            Tier::Cheap,
            "idle",
            Subject {
                app: None,
                title: None,
                surface_id: None,
            },
            serde_json::json!({ "idle": true }),
        ))
    }

    fn reset(&mut self) {
        self.last_idle = None;
    }
}

#[derive(Default)]
struct LockSource {
    last_locked: Option<bool>,
}

impl ActivitySource for LockSource {
    fn name(&self) -> &'static str {
        "lock"
    }
    fn tier(&self) -> Tier {
        Tier::Cheap
    }

    fn tick(&mut self, ctx: &TickContext<'_>) -> Option<Envelope> {
        let Some(locked) = ctx.locked else {
            return None;
        };
        if self.last_locked == Some(locked) {
            return None;
        }
        self.last_locked = Some(locked);
        let kind = if locked { "lock" } else { "unlock" };
        Some(Envelope::new(
            "lock",
            Tier::Cheap,
            kind,
            Subject {
                app: None,
                title: None,
                surface_id: None,
            },
            serde_json::json!({ "locked": locked }),
        ))
    }

    fn snapshot(&mut self, ctx: &TickContext<'_>) -> Option<Envelope> {
        if ctx.locked != Some(true) {
            return None;
        }
        Some(Envelope::new(
            "lock",
            Tier::Cheap,
            "lock",
            Subject {
                app: None,
                title: None,
                surface_id: None,
            },
            serde_json::json!({ "locked": true }),
        ))
    }

    fn reset(&mut self) {
        self.last_locked = None;
    }
}

#[cfg(windows)]
fn os_idle_ms() -> Option<u64> {
    use windows::Win32::System::SystemInformation::GetTickCount;
    use windows::Win32::UI::Input::KeyboardAndMouse::{GetLastInputInfo, LASTINPUTINFO};

    let mut info = LASTINPUTINFO {
        cbSize: std::mem::size_of::<LASTINPUTINFO>() as u32,
        dwTime: 0,
    };
    let ok = unsafe { GetLastInputInfo(&mut info) };
    if !ok.as_bool() {
        return None;
    }
    let now = unsafe { GetTickCount() };
    Some(u64::from(now.wrapping_sub(info.dwTime)))
}

#[cfg(not(windows))]
fn os_idle_ms() -> Option<u64> {
    None
}

#[cfg(windows)]
fn os_session_locked() -> Option<bool> {
    use windows::Win32::System::StationsAndDesktops::{
        CloseDesktop, OpenInputDesktop, DESKTOP_CONTROL_FLAGS, DESKTOP_SWITCHDESKTOP,
    };

    match unsafe { OpenInputDesktop(DESKTOP_CONTROL_FLAGS(0), false, DESKTOP_SWITCHDESKTOP) } {
        Ok(desk) => {
            let _ = unsafe { CloseDesktop(desk) };
            Some(false)
        }
        Err(_) => Some(true),
    }
}

#[cfg(not(windows))]
fn os_session_locked() -> Option<bool> {
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    fn editor() -> Subject {
        Subject {
            app: Some("Editor".into()),
            surface_id: Some("one".into()),
            title: None,
        }
    }

    #[test]
    fn six_minutes_of_polls_emit_only_linked_checkpoints() {
        let mut source = ForegroundSource::default();
        let start = Instant::now();
        let mut last = None;
        for sec in 0..=360 {
            let sample = source.observe(editor(), true, start + Duration::from_secs(sec), false);
            assert_eq!(sample.is_some(), sec % 30 == 0);
            if let Some(env) = sample {
                assert_eq!(env.payload["previous_focus_at"], serde_json::json!(last));
                assert_eq!(
                    env.signal.kind,
                    if sec == 0 { "focus" } else { "focus_continued" }
                );
                last = Some(env.at);
            }
        }
    }

    #[test]
    fn snapshot_and_title_change_keep_the_observed_window_chain() {
        let mut source = ForegroundSource::default();
        let start = Instant::now();
        let first = source.observe(editor(), true, start, false).unwrap();
        let pull = source
            .observe(editor(), true, start + Duration::from_secs(1), true)
            .unwrap();
        assert_eq!(pull.signal.kind, "focus_continued");
        assert_eq!(pull.payload["previous_focus_at"], first.at);
        let renamed = Subject {
            title: Some("New tab".into()),
            ..editor()
        };
        let next = source
            .observe(renamed, true, start + Duration::from_secs(2), false)
            .unwrap();
        assert_eq!(next.signal.kind, "focus");
        assert_eq!(next.payload["previous_focus_at"], pull.at);
    }

    #[test]
    fn idle_lock_missing_samples_and_collection_gaps_break_continuity() {
        let mut source = ForegroundSource::default();
        let start = Instant::now();
        for state in [(true, false), (false, true)] {
            source.observe(editor(), true, start, false);
            let ctx = TickContext {
                allowlist: &[],
                idle: Some(state.0),
                locked: Some(state.1),
            };
            assert!(source.tick(&ctx).is_none());
            assert!(source.snapshot(&ctx).is_none());
            let resumed = source.observe(editor(), true, start, false).unwrap();
            assert!(resumed.payload["previous_focus_at"].is_null());
        }
        let gap = start + Duration::from_secs(5);
        let resumed = source.observe(editor(), true, gap, false).unwrap();
        assert!(resumed.payload["previous_focus_at"].is_null());
        assert!(source.observe(editor(), false, gap, false).is_none());
        let resumed = source.observe(editor(), true, gap, false).unwrap();
        assert!(resumed.payload["previous_focus_at"].is_null());
        let changed = Subject {
            surface_id: Some("two".into()),
            ..editor()
        };
        assert!(
            source.observe(changed, true, gap, false).unwrap().payload["previous_focus_at"]
                .is_null()
        );
        let mut unavailable = ForegroundSource::default();
        unavailable.observe(editor(), false, start, false).unwrap();
        assert!(unavailable
            .observe(editor(), false, start + FOCUS_CHECKPOINT, false)
            .is_none());
        let unknown_window = Subject {
            surface_id: None,
            ..editor()
        };
        source
            .observe(unknown_window.clone(), true, gap, false)
            .unwrap();
        assert!(source
            .observe(unknown_window, true, gap + FOCUS_CHECKPOINT, false)
            .is_none());
    }

    #[test]
    fn cheap_sources_are_shared_foreground_idle_lock() {
        let sources = cheap_sources();
        let names: Vec<&str> = sources.iter().map(|s| s.name()).collect();
        assert_eq!(names, vec!["lock", "idle", "foreground"]);
        assert!(sources.iter().all(|s| s.isolation() == Isolation::Shared));
        assert!(sources.iter().all(|s| s.tier() == Tier::Cheap));
    }
}
