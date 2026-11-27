let activeFlagHandler = null;
let activeNoticeHandler = null;
let listenersBound = false;
let lastBlurFlagAt = 0;
let lastClipNoticeAt = 0;
let fullscreenArmed = false;

function notifyBlocked(msg, eventType = "clipboard_blocked") {
  const now = Date.now();
  if (now - lastClipNoticeAt > 900) {
    lastClipNoticeAt = now;
    activeNoticeHandler?.(msg);
    activeFlagHandler?.(eventType, msg);
  }
}

function handleVisibilityChange() {
  if (document.hidden && activeFlagHandler) {
    lastBlurFlagAt = Date.now();
    activeFlagHandler("tab_switch", "Switched browser tab");
  }
}

function handleWindowBlur() {
  if (!activeFlagHandler) return;
  const now = Date.now();
  if (now - lastBlurFlagAt < 2500) return;
  lastBlurFlagAt = now;
  activeFlagHandler("window_blur", "Assessment window lost focus");
}

function handleCopyCut(ev) {
  if (!activeFlagHandler) return;
  ev.preventDefault();
  ev.stopPropagation();
  notifyBlocked("Could not copy — clipboard is disabled during assessment", "copy_blocked");
}

function handlePaste(ev) {
  if (!activeFlagHandler) return;
  ev.preventDefault();
  ev.stopPropagation();
  notifyBlocked("Could not paste — clipboard is disabled during assessment", "paste_blocked");
}

function handleContextMenu(ev) {
  if (!activeFlagHandler) return;
  ev.preventDefault();
  notifyBlocked("Could not copy — context menu disabled during assessment", "contextmenu_blocked");
}

function handleKeyDown(ev) {
  if (!activeFlagHandler) return;
  const key = ev.key.toUpperCase();
  if ((ev.ctrlKey || ev.metaKey) && ["C", "X", "V"].includes(key)) {
    ev.preventDefault();
    ev.stopPropagation();
    const verb = key === "V" ? "paste" : "copy";
    notifyBlocked(`Could not ${verb} — clipboard is disabled during assessment`, `${verb}_blocked`);
    return;
  }
  if (ev.key === "F12" || ((ev.ctrlKey || ev.metaKey) && ev.shiftKey && ["I", "J", "C"].includes(key))) {
    ev.preventDefault();
    activeFlagHandler("devtools_shortcut", "Blocked developer tools shortcut");
  }
}

function handleFullscreenChange() {
  if (fullscreenArmed && !document.fullscreenElement && activeFlagHandler) {
    activeFlagHandler("fullscreen_exit", "Exited focus fullscreen mode");
  }
}

export async function enterFocusFullscreen() {
  try {
    if (!document.fullscreenElement && document.documentElement.requestFullscreen) {
      await document.documentElement.requestFullscreen();
      fullscreenArmed = true;
      return true;
    }
  } catch {
    return false;
  }
  return false;
}

export function startProctorMonitoring(onFlag, onNotice) {
  activeFlagHandler = onFlag;
  activeNoticeHandler = onNotice;
  fullscreenArmed = Boolean(document.fullscreenElement);

  if (!listenersBound) {
    document.addEventListener("visibilitychange", handleVisibilityChange);
    window.addEventListener("blur", handleWindowBlur);
    document.addEventListener("copy", handleCopyCut, true);
    document.addEventListener("cut", handleCopyCut, true);
    document.addEventListener("paste", handlePaste, true);
    document.addEventListener("contextmenu", handleContextMenu, true);
    document.addEventListener("keydown", handleKeyDown, true);
    document.addEventListener("fullscreenchange", handleFullscreenChange);
    listenersBound = true;
  }
}

export function stopProctorMonitoring() {
  activeFlagHandler = null;
  activeNoticeHandler = null;
  fullscreenArmed = false;
  if (listenersBound) {
    document.removeEventListener("visibilitychange", handleVisibilityChange);
    window.removeEventListener("blur", handleWindowBlur);
    document.removeEventListener("copy", handleCopyCut, true);
    document.removeEventListener("cut", handleCopyCut, true);
    document.removeEventListener("paste", handlePaste, true);
    document.removeEventListener("contextmenu", handleContextMenu, true);
    document.removeEventListener("keydown", handleKeyDown, true);
    document.removeEventListener("fullscreenchange", handleFullscreenChange);
    listenersBound = false;
  }
  if (document.fullscreenElement && document.exitFullscreen) {
    document.exitFullscreen().catch(() => {});
  }
}
