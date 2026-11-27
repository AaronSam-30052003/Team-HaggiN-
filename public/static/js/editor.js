let monacoEditor = null;
let fallbackTextarea = null;
let onChangeCallback = null;
let onClipboardBlockedCb = null;

const MONACO_LANG = { python: "python", javascript: "javascript", java: "java", c: "c", cpp: "cpp" };

function currentMonacoTheme() {
  return document.documentElement.getAttribute("data-theme") === "dark" ? "vs-dark" : "vs";
}

export function setEditorTheme(themeName) {
  if (window.monaco) {
    window.monaco.editor.setTheme(themeName === "dark" ? "vs-dark" : "vs");
  }
}

function attachClipboardLock(domNode) {
  if (!domNode || domNode.dataset.clipLocked) return;
  domNode.dataset.clipLocked = "1";
  const block = (msg) => (ev) => {
    ev.preventDefault();
    ev.stopPropagation();
    onClipboardBlockedCb?.(msg);
  };
  domNode.addEventListener("copy", block("Could not copy — clipboard is disabled during assessment"), true);
  domNode.addEventListener("cut", block("Could not copy — clipboard is disabled during assessment"), true);
  domNode.addEventListener("paste", block("Could not paste — clipboard is disabled during assessment"), true);
}

export function initEditor(containerId, initialCode, language, onChange, onClipboardBlocked) {
  onChangeCallback = onChange;
  onClipboardBlockedCb = onClipboardBlocked;
  const host = document.getElementById(containerId);
  if (!host) return;
  const langId = MONACO_LANG[language] || "python";

  if (monacoEditor && window.monaco) {
    window.monaco.editor.setModelLanguage(monacoEditor.getModel(), langId);
    window.monaco.editor.setTheme(currentMonacoTheme());
    monacoEditor.setValue(initialCode || "");
    return;
  }

  if (window.require && typeof window.require === "function") {
    try {
      window.require.config({
        paths: { vs: "https://cdnjs.cloudflare.com/ajax/libs/monaco-editor/0.52.0/min/vs" },
      });
      window.require(["vs/editor/editor.main"], () => {
        host.innerHTML = "";
        monacoEditor = window.monaco.editor.create(host, {
          value: initialCode || "",
          language: langId,
          theme: currentMonacoTheme(),
          automaticLayout: true,
          minimap: { enabled: false },
          contextmenu: false,
          fontSize: 13,
          fontFamily: "'JetBrains Mono', monospace",
        });
        attachClipboardLock(monacoEditor.getDomNode());
        monacoEditor.onKeyDown((e) => {
          if ((e.ctrlKey || e.metaKey) && [window.monaco.KeyCode.KeyC, window.monaco.KeyCode.KeyX, window.monaco.KeyCode.KeyV].includes(e.keyCode)) {
            e.preventDefault();
            e.stopPropagation();
            const isPaste = e.keyCode === window.monaco.KeyCode.KeyV;
            onClipboardBlockedCb?.(`Could not ${isPaste ? "paste" : "copy"} — clipboard is disabled during assessment`);
          }
        });
        monacoEditor.onDidChangeModelContent(() => {
          if (onChangeCallback) onChangeCallback(monacoEditor.getValue());
        });
      });
      return;
    } catch {
      // Fallback
    }
  }

  host.innerHTML = "";
  fallbackTextarea = document.createElement("textarea");
  fallbackTextarea.className = "fallback-editor";
  fallbackTextarea.value = initialCode || "";
  attachClipboardLock(fallbackTextarea);
  fallbackTextarea.addEventListener("input", () => {
    if (onChangeCallback) onChangeCallback(fallbackTextarea.value);
  });
  host.appendChild(fallbackTextarea);
}

export function getEditorCode() {
  if (monacoEditor) return monacoEditor.getValue();
  return fallbackTextarea ? fallbackTextarea.value : "";
}

export function setEditorCode(code) {
  if (monacoEditor) {
    if (monacoEditor.getValue() !== code) monacoEditor.setValue(code || "");
    return;
  }
  if (fallbackTextarea) fallbackTextarea.value = code || "";
}
