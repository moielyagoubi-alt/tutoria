"""TutorIA — interface Streamlit (couche présentation).

Ce fichier ne contient ni appel direct à l'API ni logique pédagogique :
  config.py        paramètres et secrets (lus côté serveur uniquement)
  prompts.py       instructions système et gabarits de chaque mode
  chatbot.py       connexion à l'API Claude, streaming, gestion des erreurs
  conversation.py  historique et contexte
  quiz.py          validation, score et explication des QCM
  scenarios.py     scénarios de démonstration

Lancer en local :  streamlit run app.py
"""
from __future__ import annotations

import streamlit as st

from chatbot import ChatbotError, build_bot
from config import (
    DISCIPLINES,
    LEVELS,
    MODE_DISCUTER,
    MODE_QCM,
    MODES,
    OTHER_DISCIPLINE,
    Settings,
    load_settings,
)
from conversation import Conversation, ErrorInfo
from prompts import StudyContext, clean_label
from quiz import LETTERS, explanation_request
from scenarios import SCENARIOS
from security import verify_access_code

USER_AVATAR = "🧑‍🎓"
BOT_AVATAR = "🎓"


# --------------------------------------------------------------------------- #
# Paramètres et état de session
# --------------------------------------------------------------------------- #
def load_app_settings() -> Settings:
    """Lit les paramètres : secrets Streamlit d'abord, variables d'environnement ensuite."""
    try:
        secrets = dict(st.secrets)
    except Exception:  # pas de fichier de secrets (cas normal en local avec un simple .env)
        secrets = {}
    return load_settings(secrets=secrets)


def init_state(settings: Settings) -> None:
    ss = st.session_state
    if "conversation" not in ss:
        ss["conversation"] = Conversation(settings.history_limit, settings.max_history_chars)
    ss.setdefault("discipline", DISCIPLINES[0])
    ss.setdefault("custom_discipline", "")
    ss.setdefault("level", LEVELS[0])
    ss.setdefault("mode", MODE_DISCUTER)
    ss.setdefault("pending", [])        # demandes en attente : (mode, texte)
    ss.setdefault("requests_used", 0)
    ss.setdefault("authenticated", False)


def current_context() -> StudyContext:
    ss = st.session_state
    discipline = ss["discipline"]
    if discipline == OTHER_DISCIPLINE:
        discipline = clean_label(ss.get("custom_discipline", "")) or "discipline universitaire (non précisée)"
    return StudyContext(discipline=discipline, level=ss["level"])


def with_line_breaks(text: str) -> str:
    """Conserve les retours à la ligne saisis par l'étudiant (Markdown les fusionne sinon)."""
    return text.replace("\n", "  \n")


def get_bot(settings: Settings):
    if "bot" not in st.session_state:
        st.session_state["bot"] = build_bot(settings)
    return st.session_state["bot"]


# --------------------------------------------------------------------------- #
# Callbacks des boutons (exécutés AVANT le rechargement du script)
# --------------------------------------------------------------------------- #
def new_conversation() -> None:
    st.session_state["conversation"].reset()
    st.session_state["pending"] = []


def start_scenario(index: int) -> None:
    scenario = SCENARIOS[index]
    ss = st.session_state
    ss["conversation"].reset()
    ss["discipline"], ss["level"], ss["mode"] = scenario.discipline, scenario.level, scenario.mode
    ss["pending"] = [(scenario.mode, step) for step in scenario.steps]


def queue_retry() -> None:
    conv: Conversation = st.session_state["conversation"]
    if conv.last_error and conv.last_error.retry:
        st.session_state["pending"] = [conv.last_error.retry]
        conv.clear_error()


def queue_explanation(quiz_id: str) -> None:
    ss = st.session_state
    session = ss["conversation"].quizzes.get(quiz_id)
    if session is None or not session.submitted:
        return
    ss["mode"] = MODE_DISCUTER
    ss["pending"] = [(MODE_DISCUTER, explanation_request(session.quiz.title, session.result()))]


# --------------------------------------------------------------------------- #
# Affichage
# --------------------------------------------------------------------------- #
def require_access(settings: Settings) -> None:
    """Protège l'application par un code d'accès si TUTORIA_ACCESS_CODE est défini."""
    if not settings.access_code or st.session_state.get("authenticated"):
        return
    st.title("🎓 TutorIA")
    st.info("🔒 Application protégée : saisissez le code d’accès fourni par votre enseignant.")
    with st.form("access_form"):
        code = st.text_input("Code d’accès", type="password")
        entered = st.form_submit_button("Entrer")
    if entered:
        if verify_access_code(code, settings.access_code):
            st.session_state["authenticated"] = True
            st.rerun()
        st.error("Code d’accès incorrect.")
    st.stop()


def render_sidebar(settings: Settings) -> None:
    ss = st.session_state
    with st.sidebar:
        st.header("🎓 TutorIA")
        st.selectbox("Discipline", DISCIPLINES, key="discipline")
        if ss["discipline"] == OTHER_DISCIPLINE:
            st.text_input("Précisez la discipline", key="custom_discipline", max_chars=60,
                          placeholder="ex. : Sociologie, Géologie…")
        st.selectbox("Niveau", LEVELS, key="level")
        st.button("↺ Nouvelle conversation", key="new_conversation", on_click=new_conversation)
        with st.expander("🎬 Scénarios de démonstration"):
            st.caption("Chaque scénario réinitialise la conversation, règle la discipline et le mode, "
                       "puis envoie de vrais messages à l’IA.")
            for i, scenario in enumerate(SCENARIOS):
                st.button(scenario.title, key=f"scenario_{i}", on_click=start_scenario, args=(i,))
        st.divider()
        st.caption(f"Modèle : `{settings.model}`  \nRequêtes : {ss['requests_used']} / "
                   f"{settings.max_requests_per_session}")
        st.caption("Vos messages sont envoyés à l’API d’Anthropic : évitez d’y saisir des données personnelles.")


def render_missing_key() -> None:
    st.error("🔑 **Clé API Anthropic introuvable.** L’application ne peut pas encore répondre.")
    st.markdown(
        "- **En local** : copiez `.env.example` en `.env` et renseignez `ANTHROPIC_API_KEY`.\n"
        "- **Sur Streamlit Community Cloud** : *App settings → Secrets*, puis ajoutez "
        "`ANTHROPIC_API_KEY = \"votre-clé\"`.\n\n"
        "La clé n’est jamais affichée ni envoyée au navigateur."
    )


def render_welcome() -> None:
    with st.chat_message("assistant", avatar=BOT_AVATAR):
        st.markdown(
            "**Bonjour, je suis TutorIA 👋**  \n"
            "Choisissez votre discipline et votre niveau à gauche, puis un mode : *Discuter*, *Résumer*, "
            "*Exercices*, *QCM* ou *Corriger*. Les réponses sont générées en direct par Claude et je me "
            "souviens de nos échanges.  \n"
            "Pour une démonstration rapide, ouvrez **Scénarios de démonstration** dans le menu."
        )


def render_quiz(conv: Conversation, quiz_id: str) -> None:
    session = conv.quizzes.get(quiz_id)
    if session is None:
        st.caption("QCM indisponible.")
        return
    quiz = session.quiz
    st.markdown(f"#### 🧠 {quiz.title}")

    if not session.submitted:
        st.caption("Choisissez une réponse par question, puis validez.")
        with st.form(f"form_{quiz_id}"):
            choices = {}
            for i, q in enumerate(quiz.questions):
                choices[i] = st.radio(
                    f"**{i + 1}. {q.text}**",
                    options=list(range(len(q.options))),
                    format_func=lambda j, q=q: f"{LETTERS[j]}. {q.options[j]}",
                    index=None,
                    key=f"{quiz_id}_q{i}",
                )
            validated = st.form_submit_button("✅ Valider mes réponses")
        if validated:
            session.submit(choices)
            st.rerun()
        return

    result = session.result()
    summary = f"**Score : {result.score} / {result.total}** ({result.percent:.0f} %)"
    if result.percent >= 70:
        st.success(summary)
    elif result.percent >= 40:
        st.warning(summary)
    else:
        st.error(summary)
    for i, q in enumerate(quiz.questions):
        chosen = session.answers.get(i)
        if chosen == q.answer:
            st.markdown(f"✅ **{i + 1}. {q.text}**  \nVotre réponse : **{LETTERS[chosen]}. {q.options[chosen]}**")
        else:
            mine = "non répondue" if chosen is None else f"{LETTERS[chosen]}. {q.options[chosen]}"
            st.markdown(f"❌ **{i + 1}. {q.text}**  \nVotre réponse : {mine}  \n"
                        f"Bonne réponse : **{LETTERS[q.answer]}. {q.options[q.answer]}**")
        if q.explanation:
            st.caption(f"💡 {q.explanation}")
    if result.wrong:
        st.button("🔎 Expliquer mes erreurs", key=f"explain_{quiz_id}", on_click=queue_explanation,
                  args=(quiz_id,))


def render_conversation(conv: Conversation) -> None:
    if not conv.messages:
        render_welcome()
    for message in conv.messages:
        avatar = USER_AVATAR if message.role == "user" else BOT_AVATAR
        with st.chat_message(message.role, avatar=avatar):
            if message.quiz_id:
                render_quiz(conv, message.quiz_id)
            elif message.role == "user":
                st.caption(MODES[message.mode].label)
                st.markdown(with_line_breaks(message.display))
            else:
                st.markdown(message.display)
                if message.interrupted:
                    st.warning("⚠️ Réponse interrompue.")
                if message.truncated:
                    st.caption("✂️ Réponse coupée par la limite de longueur : écrivez « continue » pour la suite.")


def render_error(conv: Conversation) -> None:
    error = conv.last_error
    if error is None:
        return
    st.error(error.message, icon="⚠️")
    if error.retry:
        st.button("↻ Réessayer", key="retry_button", on_click=queue_retry)


# --------------------------------------------------------------------------- #
# Traitement d'une demande
# --------------------------------------------------------------------------- #
def process_turn(bot, settings: Settings, conv: Conversation, mode: str, text: str) -> bool:
    """Affiche la demande, appelle l'IA (réponse en streaming) et retourne True en cas de succès."""
    ss = st.session_state
    if ss["requests_used"] >= settings.max_requests_per_session:
        conv.last_error = ErrorInfo(
            f"Limite de {settings.max_requests_per_session} requêtes atteinte pour cette session. "
            "Rechargez la page pour recommencer ou contactez l’administrateur.", "session_limit")
        return False
    ss["requests_used"] += 1
    ctx = current_context()

    with st.chat_message("user", avatar=USER_AVATAR):
        st.caption(MODES[mode].label)
        st.markdown(with_line_breaks(text))
    with st.chat_message("assistant", avatar=BOT_AVATAR):
        if mode == MODE_QCM:
            with st.spinner("TutorIA prépare votre QCM…"):
                result = bot.respond(conv, mode, text, ctx)
        else:
            area = st.empty()
            area.markdown("▌ *TutorIA réfléchit…*")  # indicateur de génération en cours
            result = bot.respond(conv, mode, text, ctx, on_delta=lambda partial: area.markdown(partial + " ▌"))
    return result.ok


def main() -> None:
    st.set_page_config(page_title="TutorIA — Assistant pédagogique", page_icon="🎓",
                       initial_sidebar_state="expanded")
    settings = load_app_settings()
    init_state(settings)
    require_access(settings)
    render_sidebar(settings)

    st.title("🎓 TutorIA")
    st.caption("Votre tuteur universitaire : comprendre, résumer, s’exercer, se corriger et se tester.")
    if not settings.has_api_key:
        render_missing_key()
        st.stop()

    ss = st.session_state
    conv: Conversation = ss["conversation"]
    conv.drop_incomplete()  # une exécution interrompue a pu laisser une demande sans réponse

    st.radio("Mode pédagogique", list(MODES), format_func=lambda key: MODES[key].label,
             horizontal=True, key="mode", label_visibility="collapsed")
    st.caption(MODES[ss["mode"]].help)
    user_text = st.chat_input(MODES[ss["mode"]].placeholder, max_chars=settings.max_input_chars)

    steps = list(ss["pending"])  # scénario, relance ou explication d'erreurs en attente
    ss["pending"] = []
    if user_text:
        steps = [(ss["mode"], user_text)]
    if steps:
        conv.clear_error()

    render_conversation(conv)
    render_error(conv)
    if not steps:
        return

    try:
        bot = get_bot(settings)
    except ChatbotError as exc:
        st.error(exc.user_message)
        st.stop()
    for mode, text in steps:
        if not process_turn(bot, settings, conv, mode, text):
            break
    st.rerun()  # réaffiche tout depuis l'historique (réponse, QCM, éventuelle erreur)


if __name__ == "__main__":
    main()
