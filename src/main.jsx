import React, { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { Camera, Check, Loader2, Mic, Plus, RefreshCw, Sparkles, Trash2, Volume2, X } from "lucide-react";
import "./styles.css";

const API_BASE = (import.meta.env.VITE_API_URL || defaultApiBase()).replace(/\/$/, "");

function defaultApiBase() {
  const host = ["localhost", "127.0.0.1"].includes(window.location.hostname) ? "127.0.0.1" : window.location.hostname;
  return `${window.location.protocol}//${host}:8000/api`;
}
const TEXT = {
  en: {
    title: "Macro-perfect meals from your fridge",
    ready: "Ready",
    reset: "Reset",
    fridgeScan: "Fridge Scan",
    uploadFridgeImage: "Take or choose fridge image",
    confirmedIngredients: "confirmed ingredients",
    ingredients: "Ingredients",
    addWithVoice: "Add with voice",
    addIngredient: "Add ingredient",
    ingredientName: "Ingredient name",
    quantity: "Quantity",
    removeIngredient: "Remove ingredient",
    toggleConfirmed: "Toggle confirmed",
    ingredientEmpty: "Take a fridge photo, choose an image, or add ingredients manually.",
    macroTargets: "Macro Targets",
    skip: "Skip",
    calories: "calories",
    protein: "protein",
    carbs: "carbs",
    fat: "fat",
    generateRecipes: "Generate Recipes",
    recipes: "Recipes",
    details: "Details",
    recipeEmpty: "Recipes will appear here after generation. If none fit the macro target, NutriLens suggests relaxing constraints.",
    aiPowered: "AI-Powered",
    instructions: "Instructions",
    readAll: "Read all instructions aloud",
    readStep: "Read this step aloud",
    close: "Close",
    ingredientsDetected: "Ingredients detected",
    scanning: "Scanning image with Gemini Vision",
    imageScanFailed: "Image scan failed",
    generating: "Generating macro-aligned recipes",
    generated: "Recipes generated",
    generationFailed: "Recipe generation failed",
    voiceUnavailable: "Speech recognition is not available in this browser.",
    voiceFailed: "Speech recognition failed.",
    voiceAdded: "Voice ingredients added",
    newSession: "New session ready",
    disclaimer: "Please check for ingredient freshness and allergens before cooking.",
    macroEstimateWarning: "AI-estimated macros",
    notes: "Notes",
    step: "Step",
  },
  de: {
    title: "Makro-passende Mahlzeiten aus deinem Kühlschrank",
    ready: "Bereit",
    reset: "Zurücksetzen",
    fridgeScan: "Kühlschrank-Scan",
    uploadFridgeImage: "Kühlschrankbild aufnehmen oder auswählen",
    confirmedIngredients: "bestätigte Zutaten",
    ingredients: "Zutaten",
    addWithVoice: "Per Sprache hinzufügen",
    addIngredient: "Zutat hinzufügen",
    ingredientName: "Zutatenname",
    quantity: "Menge",
    removeIngredient: "Zutat entfernen",
    toggleConfirmed: "Bestätigung umschalten",
    ingredientEmpty: "Nimm ein Kühlschrankfoto auf, wähle ein Bild aus oder füge Zutaten manuell hinzu.",
    macroTargets: "Makroziele",
    skip: "Überspringen",
    calories: "Kalorien",
    protein: "Protein",
    carbs: "Kohlenhydrate",
    fat: "Fett",
    generateRecipes: "Rezepte generieren",
    recipes: "Rezepte",
    details: "Details",
    recipeEmpty: "Nach der Generierung erscheinen hier Rezepte. Wenn keines zu den Makrozielen passt, schlägt NutriLens lockerere Vorgaben vor.",
    aiPowered: "KI-gestützt",
    instructions: "Zubereitung",
    readAll: "Alle Schritte vorlesen",
    readStep: "Diesen Schritt vorlesen",
    close: "Schließen",
    ingredientsDetected: "Zutaten erkannt",
    scanning: "Bild wird mit Gemini Vision analysiert",
    imageScanFailed: "Bildanalyse fehlgeschlagen",
    generating: "Makro-passende Rezepte werden generiert",
    generated: "Rezepte generiert",
    generationFailed: "Rezeptgenerierung fehlgeschlagen",
    voiceUnavailable: "Spracherkennung ist in diesem Browser nicht verfügbar.",
    voiceFailed: "Spracherkennung fehlgeschlagen.",
    voiceAdded: "Sprach-Zutaten hinzugefügt",
    newSession: "Neue Sitzung bereit",
    disclaimer: "Bitte prüfe vor dem Kochen die Frische der Zutaten und mögliche Allergene.",
    macroEstimateWarning: "KI-geschätzte Makros",
    notes: "Hinweise",
    step: "Schritt",
  },
};

const LANG_META = {
  en: { speech: "en-US", voice: /^en[-_]/i },
  de: { speech: "de-DE", voice: /^de[-_]/i },
};

async function apiJson(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, { headers: { "Content-Type": "application/json", ...(options.headers || {}) }, ...options });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response));
  }
  return response.json();
}

async function responseErrorMessage(response) {
  const data = await response.clone().json().catch(() => null);
  const text = data ? "" : await response.clone().text().catch(() => "");
  return detailToMessage(data?.detail) || detailToMessage(data) || text.trim() || `${response.status} ${response.statusText || "Request failed"}`;
}

function detailToMessage(detail) {
  if (!detail) return "";
  if (typeof detail === "string") return detail.trim();
  if (Array.isArray(detail)) return detail.map(detailToMessage).filter(Boolean).join(" ");
  if (typeof detail === "object") return detailToMessage(detail.message) || detailToMessage(detail.msg) || JSON.stringify(detail);
  return String(detail).trim();
}

async function createOrRestoreSession(sessionId) {
  return apiJson("/sessions", { method: "POST", body: JSON.stringify({ session_id: sessionId || null }) });
}

async function scanImage(file, sessionId) {
  const body = new FormData();
  body.append("file", file);
  if (sessionId) body.append("session_id", sessionId);
  const response = await fetch(`${API_BASE}/scan-image`, { method: "POST", body });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response));
  }
  return response.json();
}

function emptyMacros() {
  return { calories: "", protein: "", carbs: "", fat: "" };
}

function toMacroPayload(macros) {
  const mapped = Object.fromEntries(Object.entries(macros).map(([key, value]) => [key, value === "" ? null : Number(value)]));
  return Object.values(mapped).some((value) => value !== null && value > 0) ? mapped : null;
}

function clientId() {
  return window.crypto?.randomUUID?.() || `ingredient-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function withClientIds(items) {
  return (items || []).map((item) => item._clientId ? item : { ...item, _clientId: clientId() });
}

function ingredientForApi(item) {
  const { _clientId, ...payload } = item;
  return { ...payload, name: payload.name.trim() || "ingredient", quantity: payload.quantity?.trim() || null };
}

function App() {
  const [language, setLanguage] = useState(localStorage.getItem("nutrilens-language") || "en");
  const [sessionId, setSessionId] = useState(localStorage.getItem("nutrilens-session-id"));
  const [ingredients, setIngredients] = useState([]);
  const [macros, setMacros] = useState(emptyMacros());
  const [recipes, setRecipes] = useState([]);
  const [selectedRecipe, setSelectedRecipe] = useState(null);
  const [preview, setPreview] = useState("/nutrilens-preview.svg");
  const [status, setStatus] = useState(TEXT[language].ready);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [voiceActive, setVoiceActive] = useState(false);
  const recognitionRef = useRef(null);
  const confirmedCount = useMemo(() => ingredients.filter((item) => item.confirmed).length, [ingredients]);
  const t = (key) => TEXT[language][key] || TEXT.en[key] || key;

  function changeLanguage(nextLanguage) {
    setLanguage(nextLanguage);
    localStorage.setItem("nutrilens-language", nextLanguage);
    setStatus(TEXT[nextLanguage].ready);
  }

  useEffect(() => {
    createOrRestoreSession(sessionId).then((session) => {
      setSessionId(session.session_id);
      localStorage.setItem("nutrilens-session-id", session.session_id);
      setIngredients(withClientIds(session.ingredients));
      setRecipes(session.recipes || []);
      if (session.macro_targets) setMacros(Object.fromEntries(["calories", "protein", "carbs", "fat"].map((key) => [key, session.macro_targets[key] ?? ""])));
    }).catch((err) => setError(err.message));
  }, []);

  async function persistIngredients(nextIngredients) {
    const normalized = withClientIds(nextIngredients);
    setIngredients(normalized);
    if (!sessionId) return;
    const session = await apiJson(`/sessions/${sessionId}/ingredients`, { method: "PUT", body: JSON.stringify({ ingredients: normalized.map(ingredientForApi) }) });
    setIngredients(withClientIds(session.ingredients || normalized));
  }

  function updateIngredientLocal(index, patch) {
    setIngredients((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, ...patch } : item));
  }

  async function handleUpload(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    setBusy(true);
    setError("");
    setStatus(t("scanning"));
    setPreview(URL.createObjectURL(file));
    try {
      const result = await scanImage(file, sessionId);
      setSessionId(result.session_id);
      localStorage.setItem("nutrilens-session-id", result.session_id);
      setIngredients(withClientIds(result.ingredients));
      setStatus(result.warnings?.length ? result.warnings.join(" ") : t("ingredientsDetected"));
    } catch (err) {
      setError(err.message);
      setStatus(t("imageScanFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function addIngredient(name = "") {
    const cleanName = name.trim() || "new ingredient";
    await persistIngredients([...ingredients, { _clientId: clientId(), name: cleanName, quantity: "", confidence: 1, source: "manual", confirmed: true }]);
  }

  async function updateIngredientAndPersist(index, patch) {
    await persistIngredients(ingredients.map((item, itemIndex) => itemIndex === index ? { ...item, ...patch } : item));
  }

  async function removeIngredient(index) {
    await persistIngredients(ingredients.filter((_, itemIndex) => itemIndex !== index));
  }

  async function saveMacros(nextMacros) {
    setMacros(nextMacros);
    if (!sessionId) return;
    await apiJson(`/sessions/${sessionId}/macros`, { method: "PUT", body: JSON.stringify({ macro_targets: toMacroPayload(nextMacros) }) });
  }

  async function generateRecipes() {
    setBusy(true);
    setError("");
    setStatus(t("generating"));
    try {
      const result = await apiJson("/recipes", { method: "POST", body: JSON.stringify({ session_id: sessionId, ingredients, macro_targets: toMacroPayload(macros), language }) });
      setRecipes(result.recipes || []);
      setStatus(result.message || t("generated"));
    } catch (err) {
      setError(err.message);
      setStatus(t("generationFailed"));
    } finally {
      setBusy(false);
    }
  }

  function startVoice() {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setError(t("voiceUnavailable"));
      return;
    }
    const recognition = new SpeechRecognition();
    recognition.lang = LANG_META[language].speech;
    recognition.interimResults = false;
    recognition.onstart = () => setVoiceActive(true);
    recognition.onend = () => setVoiceActive(false);
    recognition.onerror = (event) => setError(event.error || t("voiceFailed"));
    recognition.onresult = async (event) => {
      const transcript = event.results[0][0].transcript;
      const result = await apiJson("/transcript", { method: "POST", body: JSON.stringify({ session_id: sessionId, transcript }) });
      await persistIngredients([...ingredients, ...withClientIds(result.ingredients)]);
      setStatus(result.warnings?.length ? result.warnings.join(" ") : t("voiceAdded"));
    };
    recognitionRef.current = recognition;
    recognition.start();
  }

  async function resetSession() {
    if (sessionId) await apiJson(`/sessions/${sessionId}`, { method: "DELETE" }).catch(() => null);
    localStorage.removeItem("nutrilens-session-id");
    setSessionId(null);
    setIngredients([]);
    setRecipes([]);
    setMacros(emptyMacros());
    setPreview("/nutrilens-preview.svg");
    const session = await createOrRestoreSession(null);
    setSessionId(session.session_id);
    localStorage.setItem("nutrilens-session-id", session.session_id);
    setStatus(t("newSession"));
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <div>
          <p className="eyebrow">NutriLens</p>
          <h1>{t("title")}</h1>
        </div>
        <div className="top-actions">
          <div className="segmented-control" aria-label="Language">
            <button className={language === "en" ? "active" : ""} onClick={() => changeLanguage("en")}>EN</button>
            <button className={language === "de" ? "active" : ""} onClick={() => changeLanguage("de")}>DE</button>
          </div>
          <button className="ghost-button" onClick={resetSession} title={t("reset")}><RefreshCw size={18} />{t("reset")}</button>
        </div>
      </header>

      <section className="status-band">
        <div><Sparkles size={18} /><span>{t("aiPowered")}</span></div>
        <p>{status}</p>
        {error && <strong>{error}</strong>}
      </section>

      <section className="workflow-grid">
        <div className="workspace-panel scan-panel">
          <div className="panel-heading">
            <h2>{t("fridgeScan")}</h2>
            <label className="icon-button" title={t("uploadFridgeImage")}>
              <Camera size={20} />
              <input type="file" accept="image/png,image/jpeg,image/webp,image/heic,image/heif" capture="environment" onChange={handleUpload} />
            </label>
          </div>
          <img className="preview-image" src={preview} alt="Selected fridge preview" />
          <div className="scan-meta">
            <span>{confirmedCount} {t("confirmedIngredients")}</span>
            {busy && <Loader2 className="spin" size={18} />}
          </div>
        </div>

        <div className="workspace-panel">
          <div className="panel-heading">
            <h2>{t("ingredients")}</h2>
            <div className="button-row">
              <button className="icon-button" onClick={startVoice} title={t("addWithVoice")}><Mic size={18} className={voiceActive ? "recording" : ""} /></button>
              <button className="icon-button" onClick={() => addIngredient()} title={t("addIngredient")}><Plus size={18} /></button>
            </div>
          </div>
          <div className="ingredient-list">
            {ingredients.map((item, index) => (
              <div className="ingredient-row" key={item._clientId}>
                <button className={item.confirmed ? "state-button active" : "state-button"} onClick={() => updateIngredientAndPersist(index, { confirmed: !item.confirmed })} title={t("toggleConfirmed")}>{item.confirmed ? <Check size={16} /> : <X size={16} />}</button>
                <input value={item.name} onChange={(event) => updateIngredientLocal(index, { name: event.target.value })} onBlur={() => persistIngredients(ingredients)} aria-label={t("ingredientName")} />
                <input value={item.quantity || ""} onChange={(event) => updateIngredientLocal(index, { quantity: event.target.value })} onBlur={() => persistIngredients(ingredients)} aria-label={t("quantity")} placeholder="qty" />
                <span className="confidence">{Math.round((item.confidence || 1) * 100)}%</span>
                <button className="state-button" onClick={() => removeIngredient(index)} title={t("removeIngredient")}><Trash2 size={16} /></button>
              </div>
            ))}
            {!ingredients.length && <p className="empty-text">{t("ingredientEmpty")}</p>}
          </div>
        </div>

        <div className="workspace-panel">
          <div className="panel-heading">
            <h2>{t("macroTargets")}</h2>
            <button className="ghost-button compact" onClick={() => saveMacros(emptyMacros())}>{t("skip")}</button>
          </div>
          <div className="macro-grid">
            {["calories", "protein", "carbs", "fat"].map((key) => (
              <label key={key}>
                <span>{t(key)}</span>
                <input type="number" min="0" value={macros[key]} onChange={(event) => saveMacros({ ...macros, [key]: event.target.value })} />
              </label>
            ))}
          </div>
          <button className="primary-button" disabled={busy || confirmedCount < 2} onClick={generateRecipes}>{busy ? <Loader2 className="spin" size={18} /> : <Sparkles size={18} />}{t("generateRecipes")}</button>
        </div>
      </section>

      <section className="recipe-section">
        <div className="section-heading">
          <h2>{t("recipes")}</h2>
          <span>{t("disclaimer")}</span>
        </div>
        <div className="recipe-grid">
          {recipes.map((recipe) => <RecipeCard key={recipe.id} recipe={recipe} onOpen={() => setSelectedRecipe(recipe)} t={t} />)}
          {!recipes.length && <p className="empty-text wide">{t("recipeEmpty")}</p>}
        </div>
      </section>

      {selectedRecipe && <RecipeDialog recipe={selectedRecipe} onClose={() => setSelectedRecipe(null)} language={language} t={t} />}
    </main>
  );
}

function RecipeCard({ recipe, onOpen, t }) {
  return (
    <article className="recipe-card">
      <div className="recipe-card-head">
        <h3>{recipe.name}</h3>
        <span>{t("aiPowered")}</span>
      </div>
      <p>{recipe.description}</p>
      <MacroSummary macros={recipe.macros} />
      {recipe.warnings?.length > 0 && <p className="recipe-warning compact-warning">{t("macroEstimateWarning")}</p>}
      <button className="ghost-button" onClick={onOpen}>{t("details")}</button>
    </article>
  );
}

function MacroSummary({ macros }) {
  return (
    <div className="macro-summary">
      <span>{Math.round(macros?.calories || 0)} kcal</span>
      <span>{Math.round(macros?.protein || 0)}g protein</span>
      <span>{Math.round(macros?.carbs || 0)}g carbs</span>
      <span>{Math.round(macros?.fat || 0)}g fat</span>
    </div>
  );
}

function voiceForLanguage(language) {
  const voices = window.speechSynthesis?.getVoices?.() || [];
  const matcher = LANG_META[language].voice;
  return voices.find((voice) => matcher.test(voice.lang) && /natural|online|google|microsoft/i.test(voice.name)) || voices.find((voice) => matcher.test(voice.lang)) || null;
}

function speakText(text, language) {
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = LANG_META[language].speech;
  utterance.rate = 0.92;
  utterance.pitch = 1;
  const voice = voiceForLanguage(language);
  if (voice) utterance.voice = voice;
  window.speechSynthesis.speak(utterance);
}

function RecipeDialog({ recipe, onClose, language, t }) {
  useEffect(() => {
    const loadVoices = () => window.speechSynthesis?.getVoices?.();
    loadVoices();
    window.speechSynthesis?.addEventListener?.("voiceschanged", loadVoices);
    return () => window.speechSynthesis?.removeEventListener?.("voiceschanged", loadVoices);
  }, []);

  function speakAll() {
    const text = recipe.instructions.map((instruction, index) => `${t("step")} ${index + 1}. ${instruction}`).join(" ");
    speakText(text, language);
  }

  return (
    <div className="modal-backdrop">
      <dialog open className="recipe-dialog">
        <div className="dialog-head">
          <div>
            <p className="eyebrow">{t("aiPowered")}</p>
            <h2>{recipe.name}</h2>
          </div>
          <button className="icon-button" onClick={onClose} title={t("close")}><X size={18} /></button>
        </div>
        <MacroSummary macros={recipe.macros} />
        {recipe.warnings?.length > 0 && (
          <section className="warning-box">
            <h3>{t("notes")}</h3>
            <ul>{recipe.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>
          </section>
        )}
        <div className="detail-columns">
          <section>
            <h3>{t("ingredients")}</h3>
            <ul>{recipe.ingredients.map((item) => <li key={item}>{item}</li>)}</ul>
          </section>
          <section>
            <div className="instructions-heading">
              <h3>{t("instructions")}</h3>
              <button className="icon-button" onClick={speakAll} title={t("readAll")}><Volume2 size={18} /></button>
            </div>
            <ol className="instruction-list">
              {recipe.instructions.map((instruction, index) => (
                <li key={`${instruction}-${index}`}>
                  <span>{instruction}</span>
                  <button className="state-button" onClick={() => speakText(`${t("step")} ${index + 1}. ${instruction}`, language)} title={t("readStep")}><Volume2 size={16} /></button>
                </li>
              ))}
            </ol>
          </section>
        </div>
        <p className="disclaimer">{language === "de" ? t("disclaimer") : recipe.safety_disclaimer || t("disclaimer")}</p>
      </dialog>
    </div>
  );
}

createRoot(document.getElementById("root")).render(<App />);
