import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { AvatarPanel } from "@/features/avatar/AvatarPanel";
import { ChatView } from "@/features/chat/ChatView";
import { FirstRunOnboarding } from "@/features/onboarding/FirstRunOnboarding";
import { FloatingPersona } from "@/features/avatar/FloatingPersona";
import { MobileNavDrawer } from "@/features/shell/MobileNavDrawer";
import { MobileTopBar } from "@/features/shell/MobileTopBar";
import { PanelResizeHandle } from "@/components/PanelResizeHandle";
import { SessionSidebar } from "@/features/sessions/SessionSidebar";
import { Toasts } from "@/features/notifications/Toasts";
import { NotificationDrawer } from "@/features/notifications/NotificationDrawer";
import { useIsMobile } from "./hooks/useIsMobile";
import { useMobileViewport } from "./hooks/useMobileViewport";
import { desktop } from "./desktop/commands";
import { listenPersonaVisibility } from "./desktop/events";
import { isTauri } from "./desktop/runtime";
import { api } from "./api";
import { setCrashContextProvider } from "./crashContext";
import { useActivityReporter } from "./hooks/useActivityReporter";
import { useAssistantSocket } from "./hooks/useAssistantSocket";
import { useSessionHistory } from "./hooks/useSessionHistory";
import { useTrayPresence } from "./hooks/useTrayPresence";
import { usePresenceReporter } from "./hooks/usePresenceReporter";
import { debugLog } from "./log";
import { useAssistantStore } from "./store";
import { useWorldStore } from "./stores/useWorldStore";
import { useWorkStore } from "@/features/tasks/useWorkStore";
import { workCanDock } from "@/features/tasks/workLayout";

const WorkDrawer = lazy(() => import("@/features/tasks/WorkDrawer"));

// Code-split the two heaviest, on-demand surfaces (phase 4b). The settings
// drawer is a large tree only needed once the user opens it; the persona
// window is a whole separate hash route / Tauri window the main window never
// shows. Both leave the initial main-window bundle via their own chunks.
const SettingsDrawer = lazy(() =>
  import("@/features/settings/SettingsDrawer").then((m) => ({
    default: m.SettingsDrawer,
  })),
);
const PersonaWindow = lazy(() =>
  import("@/features/persona/PersonaWindow").then((m) => ({
    default: m.PersonaWindow,
  })),
);

/** Tiny hash-router. ``location.hash === "#/persona"`` -> the persona
 * HUD. Anything else -> the full chat layout. We avoid pulling in a
 * routing library because the surface is a single switch that never
 * grows beyond this. */
function useRoute(): "main" | "persona" {
  const [route, setRoute] = useState<"main" | "persona">(() =>
    typeof window !== "undefined" && window.location.hash.startsWith("#/persona")
      ? "persona"
      : "main",
  );
  useEffect(() => {
    const onHashChange = () => {
      setRoute(window.location.hash.startsWith("#/persona") ? "persona" : "main");
    };
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);
  return route;
}

/** Main-window-only side effect: keep the ``personaWindowVisible``
 * store slice in lockstep with the OS-level visibility of the persona
 * window. Seeds the initial value via ``invoke("is_persona_visible")``
 * and then subscribes to the ``persona-visibility`` Tauri event so any
 * trigger (top-bar button, tray menu, X button) flips the flag. The
 * event subscription is a no-op outside of Tauri so the browser layout
 * is untouched.
 *
 * Also re-applies the user's ``personaAlwaysOnTop`` preference every
 * time the persona window becomes visible. We can't trust the OS to
 * remember the flag across window recreations (Tauri tears the window
 * down on close in some configurations), and the
 * ``tauri-plugin-window-state`` plugin only persists position + size,
 * not always-on-top -- so we own this bit explicitly via
 * ``localStorage`` round-trip. */
function usePersonaVisibilitySync() {
  const setPersonaWindowVisible = useAssistantStore(
    (s) => s.setPersonaWindowVisible,
  );
  const personaAlwaysOnTop = useAssistantStore((s) => s.personaAlwaysOnTop);
  // Pull through a ref so the listener callback below always sees the
  // current preference without re-subscribing whenever the user
  // toggles the checkbox in settings.
  const personaAlwaysOnTopRef = useRef(personaAlwaysOnTop);
  useEffect(() => {
    personaAlwaysOnTopRef.current = personaAlwaysOnTop;
  }, [personaAlwaysOnTop]);

  useEffect(() => {
    let cancelled = false;
    let unlisten: (() => void) | null = null;

    const applyAlwaysOnTopIfVisible = (visible: boolean) => {
      if (!visible) return;
      void desktop.setPersonaAlwaysOnTop(personaAlwaysOnTopRef.current);
    };

    void desktop.isPersonaVisible().then((value) => {
      if (cancelled) return;
      const visible = Boolean(value);
      setPersonaWindowVisible(visible);
      applyAlwaysOnTopIfVisible(visible);
    });

    void listenPersonaVisibility((visible) => {
      if (cancelled) return;
      setPersonaWindowVisible(visible);
      applyAlwaysOnTopIfVisible(visible);
    }).then((teardown) => {
      if (cancelled) {
        teardown();
      } else {
        unlisten = teardown;
      }
    });

    return () => {
      cancelled = true;
      if (unlisten) {
        unlisten();
      }
    };
  }, [setPersonaWindowVisible]);
}

export default function App() {
  const { send, sendBytes } = useAssistantSocket();
  // Both layouts: the phone tree has no always-mounted sidebar to do it.
  useSessionHistory();
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  // Keep the lazy settings chunk out of the initial load: don't mount the
  // drawer until it's been opened once, then keep it mounted so its internal
  // state (active tab, drafts) survives close/reopen.
  const [settingsMounted, setSettingsMounted] = useState(false);
  useEffect(() => {
    if (settingsOpen) setSettingsMounted(true);
  }, [settingsOpen]);
  const setAvatarCovered = useAssistantStore((s) => s.setAvatarCovered);
  const route = useRoute();
  const tauri = isTauri();
  const isMobile = useIsMobile();
  useMobileViewport(isMobile);
  const mobilePersonaVisible = useAssistantStore(
    (s) => s.mobilePersonaVisible,
  );
  const toggleMobilePersona = useAssistantStore((s) => s.toggleMobilePersona);
  const personaVisible = useAssistantStore((s) => s.personaWindowVisible);
  const personaPanelWidth = useAssistantStore((s) => s.personaPanelWidth);
  const setPersonaPanelWidth = useAssistantStore(
    (s) => s.setPersonaPanelWidth,
  );
  const leftSidebarCollapsed = useAssistantStore(
    (s) => s.leftSidebarCollapsed,
  );
  const toggleLeftSidebar = useAssistantStore((s) => s.toggleLeftSidebar);
  const workOpen = useWorkStore((s) => s.open);
  const [workMounted, setWorkMounted] = useState(false);
  const [workWidth, setWorkWidth] = useState(420);
  const [viewportWidth, setViewportWidth] = useState(window.innerWidth);
  useEffect(() => {
    const resize = () => setViewportWidth(window.innerWidth);
    window.addEventListener("resize", resize);
    return () => window.removeEventListener("resize", resize);
  }, []);
  useEffect(() => { if (workOpen) setWorkMounted(true); }, [workOpen]);
  const workDocked = workCanDock(viewportWidth, leftSidebarCollapsed,
    personaVisible, personaPanelWidth, workWidth);
  const workDrawer = workMounted ? <Suspense fallback={null}>
    <WorkDrawer open={workOpen} mobile={isMobile} docked={workDocked} width={workWidth} />
  </Suspense> : null;

  // Subscribe only on the main window. The persona window doesn't need
  // to know its own visibility (it can ask the OS / DOM directly) and
  // shouldn't double-subscribe to the event bus.
  // The drawer's opaque panel sits over the avatar rail on desktop and
  // over the whole viewport on a phone, so nothing the rig renders while
  // it is open can be seen. Suspend rather than unmount: the model and
  // its textures stay resident and closing the drawer resumes instantly.
  useEffect(() => {
    setAvatarCovered(settingsOpen || (workOpen && (isMobile || !workDocked)));
    return () => setAvatarCovered(false);
  }, [settingsOpen, workOpen, isMobile, workDocked, setAvatarCovered]);

  // Tell the crash reporter what the app was doing when it died. The
  // provider runs *during* a crash, so it reads the store imperatively
  // rather than closing over subscribed values — re-registering on every
  // state change would be pointless churn, and a stale closure would
  // report the wrong state at the only moment it matters. Local state
  // (route, drawer) rides along in a ref for the same reason.
  const crashStateRef = useRef({ route, settingsOpen });
  crashStateRef.current = { route, settingsOpen };
  useEffect(() => {
    setCrashContextProvider(() => {
      const s = useAssistantStore.getState();
      return {
        route: crashStateRef.current.route,
        settingsOpen: crashStateRef.current.settingsOpen,
        connection: s.connection?.status,
        connectionError: s.connection?.lastError,
        voiceMode: s.voiceMode,
        turnInProgress: s.turnInProgress,
        model: s.model,
        sessionKey: s.sessionKey,
        messages: s.messages?.length,
        audioUnlocked: s.audioUnlocked,
        avatarCovered: s.avatarCovered,
      };
    });
    return () => setCrashContextProvider(null);
  }, []);

  usePersonaVisibilitySync();

  // Forward browser tab visibility + Tauri window focus to the backend
  // as a single boolean so the typed-mode proactive timer can pause
  // while the user is heads-down in another app. Wired in the main
  // window only — the persona-window route renders its own component
  // tree (``PersonaWindow`` mounts its own reporter). Without the
  // ``enabled`` gate the persona webview would run TWO reporters (this
  // one, which runs before the ``route === "persona"`` early return,
  // plus ``PersonaWindow``'s), racing each other's debounce timers and
  // churning the audio-owner election.
  usePresenceReporter({ send, enabled: route !== "persona" });
  useTrayPresence(send, route !== "persona");

  // Activity awareness (desktop opt-in, default off). Listens for
  // collector envelopes when the toggle is on; complete no-op on the
  // browser AND when the toggle is off.
  const activityEnabled = useAssistantStore(
    (s) => s.activityAwarenessEnabled,
  );
  const activityTitleAllowlist = useAssistantStore(
    (s) => s.activityTitleAllowlist,
  );
  const setActivityAwarenessEnabled = useAssistantStore(
    (s) => s.setActivityAwarenessEnabled,
  );
  const setActivityTitleAllowlist = useAssistantStore(
    (s) => s.setActivityTitleAllowlist,
  );
  const setLoggingSettings = useAssistantStore((s) => s.setLoggingSettings);
  const setCompanionSettings = useAssistantStore(
    (s) => s.setCompanionSettings,
  );
  const setWorld = useWorldStore((s) => s.setWorld);
  // Seed the toggle from /api/settings on mount so the activity
  // reporter picks up a previously-saved opt-in without waiting for
  // the user to open the settings drawer. Failure is non-fatal:
  // default ``false`` already gives the privacy-respecting behaviour.
  // We also hydrate ``loggingSettings`` from the same payload so
  // ``debugLog`` honours the persisted "Debug logging" toggle from
  // boot — without this the batcher would start in the disabled state
  // and only flip on once the user opens the drawer.
  useEffect(() => {
    let cancelled = false;
    void api
      .getSettings()
      .then((settings) => {
        if (cancelled) return;
        const flag = Boolean(settings.activity?.awareness_enabled);
        setActivityAwarenessEnabled(flag);
        setActivityTitleAllowlist(
          Array.isArray(settings.activity?.title_allowlist)
            ? settings.activity.title_allowlist.map((name) => String(name))
            : [],
        );
        if (settings.companion) {
          setCompanionSettings(settings.companion);
        }
        if (settings.logging) {
          setLoggingSettings({
            private_text_enabled: Boolean(settings.logging.private_text_enabled),
            ui_log_enabled: Boolean(settings.logging.ui_log_enabled),
            ui_log_categories: Array.isArray(settings.logging.ui_log_categories)
              ? settings.logging.ui_log_categories.map((token) => String(token))
              : [],
            ui_log_max_batch: Number(settings.logging.ui_log_max_batch) || 50,
            ui_log_max_payload_bytes:
              Number(settings.logging.ui_log_max_payload_bytes) || 2048,
          });
          debugLog.setEnabled(Boolean(settings.logging.ui_log_enabled));
        }
      })
      .catch(() => {
        /* offline or stale backend — leave toggle at default */
      });
    return () => {
      cancelled = true;
    };
  }, [
    setActivityAwarenessEnabled,
    setActivityTitleAllowlist,
    setCompanionSettings,
    setLoggingSettings,
  ]);

  // Seed Aiko's room snapshot on mount so the avatar-panel caption can
  // show what she's doing ("at the garden, standing, stretching")
  // without waiting for the user to open the World settings tab. After
  // this initial GET the ``world_updated`` WS event keeps it live.
  // Failure is non-fatal: the caption falls back to the plain "idle"
  // line when the world is disabled or the backend is unreachable.
  useEffect(() => {
    let cancelled = false;
    void api
      .getWorld()
      .then((snapshot) => {
        if (!cancelled) setWorld(snapshot);
      })
      .catch(() => {
        /* world disabled or offline — caption stays at the idle fallback */
      });
    return () => {
      cancelled = true;
    };
  }, [setWorld]);
  useActivityReporter({
    send,
    enabled: activityEnabled,
    titleAllowlist: activityTitleAllowlist,
  });

  if (route === "persona") {
    return (
      <Suspense fallback={null}>
        <PersonaWindow send={send} sendBytes={sendBytes} />
      </Suspense>
    );
  }

  const togglePersona = () => {
    if (personaVisible) {
      void desktop.closePersona();
    } else {
      void desktop.openPersona();
    }
  };

  // ── Phone layout ──────────────────────────────────────────────────
  // Top bar + slide-in nav drawer + fullscreen settings + an in-page
  // floating persona window. The desktop tree below is left completely
  // untouched at >= 768px (see ``useIsMobile``).
  if (isMobile) {
    return (
      <div className="mobile-chat-viewport flex w-full flex-col overflow-hidden">
        <MobileTopBar
          onSetAway={away => send({ type: "set_presence_away", away })}
          onOpenNav={() => setMobileNavOpen(true)}
          onTogglePersona={toggleMobilePersona}
          personaVisible={mobilePersonaVisible}
        />
        <main className="flex min-h-0 min-w-0 flex-1 overflow-hidden">
          <ChatView send={send} sendBytes={sendBytes} />
        </main>
        {mobilePersonaVisible ? <FloatingPersona /> : null}
        <MobileNavDrawer
          open={mobileNavOpen}
          onClose={() => setMobileNavOpen(false)}
          onOpenSettings={() => setSettingsOpen(true)}
        />
        {settingsMounted ? (
          <Suspense fallback={null}>
            <SettingsDrawer
              open={settingsOpen}
              onClose={() => setSettingsOpen(false)}
            />
          </Suspense>
        ) : null}
        {/* Phones: no corner popups (they cover the composer). Toasts
            are archived only and read from the top-bar bell drawer. */}
        <NotificationDrawer />
        {workDrawer}
        <FirstRunOnboarding />
      </div>
    );
  }

  return (
    <div className="flex h-full w-full overflow-hidden">
      <SessionSidebar
        onOpenSettings={() => setSettingsOpen(true)}
        onTogglePersona={tauri ? togglePersona : undefined}
        personaWindowVisible={personaVisible}
        collapsed={leftSidebarCollapsed}
        onToggleCollapsed={toggleLeftSidebar}
      />
      <main className="flex h-full min-h-0 min-w-0 flex-1 overflow-hidden">
        <ChatView send={send} sendBytes={sendBytes} />
      </main>
      {/* The avatar rail in the main window is redundant when the
          floating persona window is showing — Aiko is already on screen
          there. Hide it cleanly so the chat column gets the space back.
          When inline, a draggable separator lives between chat and
          avatar so the user can rebalance the columns; the handle reads
          + writes ``personaPanelWidth`` (clamped + persisted in the
          store). */}
      {personaVisible ? null : (
        <>
          <PanelResizeHandle
            ariaLabel="Resize avatar panel"
            onResize={(deltaX) =>
              setPersonaPanelWidth(personaPanelWidth - deltaX)
            }
          />
          <AvatarPanel />
        </>
      )}
      {workOpen && workDocked && <PanelResizeHandle ariaLabel="Resize work drawer"
        onResize={(deltaX) => setWorkWidth((width) => Math.max(320, Math.min(640, width - deltaX)))} />}
      {workDrawer}
      {settingsMounted ? (
        <Suspense fallback={null}>
          <SettingsDrawer
            open={settingsOpen}
            onClose={() => setSettingsOpen(false)}
          />
        </Suspense>
      ) : null}
      {/* Desktop keeps the corner popups AND the archive drawer. */}
      <Toasts />
      <NotificationDrawer />
      <FirstRunOnboarding />
    </div>
  );
}
