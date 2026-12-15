
import streamlit as st
from groq import Groq
import json
import re
import io
import hashlib
import secrets
import hmac
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, HRFlowable
)

st.set_page_config(
    page_title="AI Interview Assistant",
    page_icon="🎯",
    layout="wide"
)

DATA_DIR = Path("data")
USERS_FILE = DATA_DIR / "users.json"
HISTORY_DIR = DATA_DIR / "user_history"

DATA_DIR.mkdir(exist_ok=True)
HISTORY_DIR.mkdir(exist_ok=True)


# ---------------- USER ACCOUNT FUNCTIONS ----------------

def load_users():
    if USERS_FILE.exists():
        try:
            with open(USERS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def save_users(users):
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(users, f, indent=4)


def hash_password(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        200000
    ).hex()


def register_user(username, password):
    users = load_users()
    username = username.strip().lower()

    if not username:
        return False, "Please enter a username."

    if len(username) < 3:
        return False, "Username must contain at least 3 characters."

    if not re.fullmatch(r"[a-zA-Z0-9_]+", username):
        return False, "Use only letters, numbers and underscore."

    if username in users:
        return False, "Username already exists."

    if len(password) < 8:
        return False, "Password must contain at least 8 characters."

    salt = secrets.token_hex(16)

    users[username] = {
        "salt": salt,
        "password_hash": hash_password(password, salt)
    }

    save_users(users)
    return True, "Account created successfully!"


def authenticate_user(username, password):
    users = load_users()
    username = username.strip().lower()
    user = users.get(username)

    if not user:
        return False

    entered_hash = hash_password(password, user["salt"])

    return hmac.compare_digest(
        entered_hash,
        user["password_hash"]
    )


# ---------------- HISTORY FUNCTIONS ----------------

def get_history_file(username):
    safe_username = re.sub(r"[^a-zA-Z0-9_]", "", username)
    return HISTORY_DIR / f"{safe_username}_history.json"


def load_history(username):
    history_file = get_history_file(username)

    if history_file.exists():
        try:
            with open(history_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return []

    return []


def save_history(username, history):
    with open(get_history_file(username), "w", encoding="utf-8") as f:
        json.dump(history, f, indent=4, ensure_ascii=False)


# ---------------- SCORE AND TOPIC FUNCTIONS ----------------

def extract_score(text):
    match = re.search(r"(\d+(?:\.\d+)?)\s*/\s*10", text)

    if match:
        score = float(match.group(1))
        if 0 <= score <= 10:
            return score

    return None


def get_topic(question):
    q = question.lower()

    topics = {
        "Lists & Tuples": ["list", "tuple"],
        "Memory Management": [
            "garbage", "memory", "reference counting"
        ],
        "File Handling": [
            "file", "with statement", "text file"
        ],
        "Functions": [
            "args", "kwargs", "function", "argument"
        ],
        "Exception Handling": [
            "exception", "error", "try", "except"
        ]
    }

    for topic, keywords in topics.items():
        if any(word in q for word in keywords):
            return topic

    return "Other Topics"


# ---------------- PDF REPORT FUNCTION ----------------

def create_pdf(history, username):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        alignment=TA_CENTER,
        textColor=colors.HexColor("#17365D")
    )

    story = [
        Paragraph("AI INTERVIEW ASSISTANT", title_style),
        Paragraph("Interview Performance Report", styles["Heading2"]),
        Paragraph(
            f"Username: {escape(username)}",
            styles["Normal"]
        ),
        Spacer(1, 15)
    ]

    scores = []

    for item in history:
        score = item.get("score")

        if score is None:
            score = extract_score(item.get("evaluation", ""))

        if score is not None:
            scores.append(float(score))

    story.append(Paragraph(
        f"Total Answer Evaluations: {len(history)}",
        styles["Normal"]
    ))

    if scores:
        story.append(Paragraph(
            f"Average Score: {sum(scores)/len(scores):.1f}/10",
            styles["Normal"]
        ))

        story.append(Paragraph(
            f"Highest Score: {max(scores):.1f}/10",
            styles["Normal"]
        ))

    for i, item in enumerate(history, 1):
        story.append(Spacer(1, 12))

        story.append(Paragraph(
            f"Interview {i} - {escape(str(item.get('role', '')))}",
            styles["Heading2"]
        ))

        for label, key in [
            ("Difficulty", "difficulty"),
            ("Question", "question"),
            ("Your Answer", "answer"),
            ("AI Evaluation", "evaluation")
        ]:
            content = escape(
                str(item.get(key, ""))
            ).replace("\n", "<br/>")

            story.append(Paragraph(
                f"<b>{label}:</b><br/>{content}",
                styles["BodyText"]
            ))

            story.append(Spacer(1, 7))

        score = item.get("score")

        if score is None:
            score = extract_score(item.get("evaluation", ""))

        if score is not None:
            story.append(Paragraph(
                f"<b>Score:</b> {score}/10",
                styles["BodyText"]
            ))

        story.append(
            HRFlowable(width="100%", color=colors.lightgrey)
        )

    story.append(Spacer(1, 15))
    story.append(Paragraph(
        "Created by Elsha J E",
        styles["Normal"]
    ))

    doc.build(story)
    return buffer.getvalue()


# ---------------- ADMIN DASHBOARD ----------------

def show_admin_dashboard():
    st.title("🛡️ Admin Dashboard")
    st.write("Welcome, Administrator!")

    users = load_users()

    total_users = len(users)
    total_interviews = 0
    all_scores = []
    user_details = []

    for username in users:
        user_history = load_history(username)
        total_interviews += len(user_history)

        user_scores = []

        for item in user_history:
            score = item.get("score")

            if score is None:
                score = extract_score(
                    item.get("evaluation", "")
                )

            if score is not None:
                score = float(score)
                user_scores.append(score)
                all_scores.append(score)

        user_average = (
            sum(user_scores) / len(user_scores)
            if user_scores else 0
        )

        user_details.append({
            "username": username,
            "interviews": len(user_history),
            "average": user_average
        })

    overall_average = (
        sum(all_scores) / len(all_scores)
        if all_scores else 0
    )

    col1, col2, col3 = st.columns(3)

    col1.metric("Registered Users", total_users)
    col2.metric("Total Evaluations", total_interviews)
    col3.metric(
        "Overall Average",
        f"{overall_average:.1f}/10"
    )

    st.divider()
    st.subheader("👥 Registered Users")

    if user_details:
        for user in user_details:
            username = user["username"]
            user_history = load_history(username)

            with st.expander(f"User: {username}"):

                st.write(
                    "**Total Evaluations:**",
                    user["interviews"]
                )

                st.write(
                    "**Average Score:**",
                    f"{user['average']:.1f}/10"
                )

                if user_history:
                    st.subheader("Interview Details")

                    for i, item in enumerate(user_history, 1):
                        st.markdown(f"**Interview {i}**")
                        st.write("Role:", item.get("role", ""))
                        st.write("Difficulty:", item.get("difficulty", ""))
                        st.write("Question:", item.get("question", ""))
                        st.write("Answer:", item.get("answer", ""))

                        score = item.get("score")

                        if score is None:
                            score = extract_score(
                                item.get("evaluation", "")
                            )

                        st.write(
                            "Score:",
                            f"{score}/10" if score is not None else "N/A"
                        )

                    # ADMIN PDF DOWNLOAD
                    pdf_data = create_pdf(
                        user_history,
                        username
                    )

                    st.download_button(
                        label=f"📄 Download {username}'s PDF Report",
                        data=pdf_data,
                        file_name=f"{username}_Interview_Report.pdf",
                        mime="application/pdf",
                        key=f"admin_pdf_{username}"
                    )

                else:
                    st.info(
                        "This user has not completed an interview."
                    )

    else:
        st.info("No registered users found.")

    st.divider()
    st.subheader("📊 User Performance Overview")

    for user in user_details:
        st.write(
            f"**{user['username']}** — "
            f"{user['average']:.1f}/10"
        )

        st.progress(
            min(max(user["average"] / 10, 0.0), 1.0)
        )

    st.divider()
    st.caption("Admin Dashboard | AI Interview Assistant")


# ---------------- SESSION INITIALIZATION ----------------

defaults = {
    "logged_in": False,
    "is_admin": False,
    "username": "",
    "history": [],
    "questions": [],
    "current_index": 0,
    "mock_role": "",
    "mock_difficulty": "",
    "mock_active": False,
    "evaluation": ""
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


# ---------------- LOGIN AND SIGNUP PAGE ----------------

if not st.session_state.logged_in:

    st.title("🎯 AI Interview Assistant")
    st.write("Welcome! Login or create an account to continue.")

    login_tab, signup_tab, admin_tab = st.tabs(
        ["Login", "Sign Up", "Admin Login"]
    )

    # USER LOGIN
    with login_tab:
        st.subheader("Login to Your Account")

        with st.form("login_form"):
            login_username = st.text_input("Username")
            login_password = st.text_input(
                "Password",
                type="password"
            )

            login_button = st.form_submit_button(
                "Login",
                use_container_width=True
            )

        if login_button:
            if authenticate_user(
                login_username,
                login_password
            ):
                username = login_username.strip().lower()

                st.session_state.logged_in = True
                st.session_state.is_admin = False
                st.session_state.username = username
                st.session_state.history = load_history(username)

                st.success("Login successful!")
                st.rerun()
            else:
                st.error("Invalid username or password.")

    # USER SIGNUP
    with signup_tab:
        st.subheader("Create a New Account")

        with st.form("signup_form"):
            signup_username = st.text_input("Choose Username")

            signup_password = st.text_input(
                "Choose Password",
                type="password"
            )

            confirm_password = st.text_input(
                "Confirm Password",
                type="password"
            )

            signup_button = st.form_submit_button(
                "Create Account",
                use_container_width=True
            )

        if signup_button:
            if signup_password != confirm_password:
                st.error("Passwords do not match.")
            else:
                success, message = register_user(
                    signup_username,
                    signup_password
                )

                if success:
                    st.success(message)
                    st.info("Now go to Login and sign in.")
                else:
                    st.error(message)

    # ADMIN LOGIN
    with admin_tab:
        st.subheader("Administrator Login")

        with st.form("admin_login_form"):
            admin_username = st.text_input("Admin Username")
            admin_password = st.text_input(
                "Admin Password",
                type="password"
            )

            admin_button = st.form_submit_button(
                "Admin Login",
                use_container_width=True
            )

        if admin_button:
            saved_username = st.secrets.get(
                "ADMIN_USERNAME", ""
            )

            saved_password = st.secrets.get(
                "ADMIN_PASSWORD", ""
            )

            if (
                saved_username
                and saved_password
                and hmac.compare_digest(
                    admin_username,
                    saved_username
                )
                and hmac.compare_digest(
                    admin_password,
                    saved_password
                )
            ):
                st.session_state.logged_in = True
                st.session_state.is_admin = True
                st.session_state.username = "Administrator"

                st.success("Admin login successful!")
                st.rerun()
            else:
                st.error(
                    "Invalid admin username or password."
                )

    st.divider()
    st.caption("Created by Elsha J E")

    st.stop()


# ---------------- SIDEBAR AND LOGOUT ----------------

if st.session_state.is_admin:
    st.sidebar.success("Logged in as: Administrator")
else:
    st.sidebar.success(
        f"Logged in as: {st.session_state.username}"
    )

if st.sidebar.button("Logout"):
    for key, value in defaults.items():
        st.session_state[key] = value

    st.rerun()


# ---------------- ADMIN PAGE ----------------

if st.session_state.is_admin:
    show_admin_dashboard()
    st.stop()


# ---------------- MAIN USER APPLICATION ----------------

username = st.session_state.username

st.title("🎯 AI Interview Assistant")
st.write("Prepare for your dream job with AI!")


# ---------------- START MOCK INTERVIEW ----------------

st.divider()
st.header("Start Your Mock Interview")

job_role = st.selectbox(
    "Select Job Role",
    [
        "Python Developer",
        "Java Developer",
        "Data Analyst",
        "Full Stack Developer",
        "AI Engineer"
    ]
)

difficulty = st.selectbox(
    "Select Difficulty",
    ["Beginner", "Intermediate", "Advanced"]
)

question_count = st.selectbox(
    "Number of Questions",
    [5, 10]
)

if st.button("Start Mock Interview"):
    try:
        client = Groq(
            api_key=st.secrets["GROQ_API_KEY"]
        )

        response = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[
                {
                    "role": "user",
                    "content": f"""
Generate exactly {question_count} different {difficulty}
level technical interview questions for a {job_role}.

Return only a numbered list.
Each question must be on a separate line.
Do not include answers or explanations.
"""
                }
            ]
        )

        raw_questions = response.choices[0].message.content
        questions = []

        for line in raw_questions.splitlines():
            cleaned = re.sub(
                r"^\s*(?:\d+[\.\):\-]|[-*])\s*",
                "",
                line
            ).strip()

            if cleaned:
                questions.append(cleaned)

        questions = questions[:question_count]

        if len(questions) < question_count:
            st.error(
                "AI did not generate enough questions. Please try again."
            )
        else:
            st.session_state.questions = questions
            st.session_state.current_index = 0
            st.session_state.mock_role = job_role
            st.session_state.mock_difficulty = difficulty
            st.session_state.mock_active = True
            st.session_state.evaluation = ""

            st.rerun()

    except Exception as e:
        st.error(f"Error: {e}")


# ---------------- INTERVIEW QUESTIONS ----------------

if st.session_state.mock_active:

    index = st.session_state.current_index
    questions = st.session_state.questions

    if index < len(questions):

        st.divider()
        st.subheader("📝 Mock Interview")

        st.progress((index + 1) / len(questions))
        st.write(
            f"Question {index + 1} of {len(questions)}"
        )

        st.subheader(questions[index])

        answer = st.text_area(
            "Type your answer here:",
            height=150,
            key=f"mock_answer_{index}"
        )

        if st.button("Submit Answer", key=f"submit_{index}"):

            if answer.strip():
                try:
                    client = Groq(
                        api_key=st.secrets["GROQ_API_KEY"]
                    )

                    response = client.chat.completions.create(
                        model="openai/gpt-oss-120b",
                        messages=[
                            {
                                "role": "user",
                                "content": f"""
Evaluate this interview answer.

Role: {st.session_state.mock_role}
Difficulty: {st.session_state.mock_difficulty}
Question: {questions[index]}
Answer: {answer}

Give:
1. Score out of 10
2. Correctness
3. Mistakes
4. Suggestions for improvement
5. Better sample answer

Use simple English and clear headings.
"""
                            }
                        ]
                    )

                    result = response.choices[0].message.content
                    score = extract_score(result)

                    interview = {
                        "role": st.session_state.mock_role,
                        "difficulty": st.session_state.mock_difficulty,
                        "question": questions[index],
                        "answer": answer,
                        "evaluation": result,
                        "score": score
                    }

                    st.session_state.history.append(interview)

                    save_history(
                        username,
                        st.session_state.history
                    )

                    st.session_state.evaluation = result
                    st.session_state.current_index += 1

                    st.rerun()

                except Exception as e:
                    st.error(f"Error: {e}")

            else:
                st.warning("Please enter your answer.")

    else:
        st.success("🎉 Mock Interview Completed!")
        st.balloons()

        st.write("You have completed all the questions.")

        if st.button("Start Another Mock Interview"):
            st.session_state.mock_active = False
            st.session_state.questions = []
            st.session_state.current_index = 0
            st.session_state.evaluation = ""
            st.rerun()


# ---------------- AI EVALUATION ----------------

if st.session_state.evaluation:
    st.divider()
    st.subheader("AI Evaluation - Previous Answer")
    st.markdown(st.session_state.evaluation)


# ---------------- PERFORMANCE DASHBOARD ----------------

st.divider()
st.header("📊 Interview Performance Dashboard")

history = st.session_state.history

if history:

    scores = []

    for item in history:
        score = item.get("score")

        if score is None:
            score = extract_score(
                item.get("evaluation", "")
            )

        if score is not None:
            scores.append(float(score))

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Total Answer Evaluations",
        len(history)
    )

    if scores:
        average = sum(scores) / len(scores)
        highest = max(scores)

        col2.metric("Average Score", f"{average:.1f}/10")
        col3.metric("Highest Score", f"{highest:.1f}/10")

        if average >= 8:
            st.success(
                "Excellent performance! Keep improving your skills."
            )
        elif average >= 6:
            st.info(
                "Good performance! Practice more to improve your score."
            )
        else:
            st.warning(
                "Keep practicing to improve your answers."
            )

        st.divider()
        st.subheader("📈 Score Performance")

        for answer_number, score_value in enumerate(
            scores, start=1
        ):
            score_col, bar_col = st.columns([1, 4])

            score_col.write(
                f"**Q{answer_number}: {score_value:.1f}/10**"
            )

            bar_col.progress(
                min(max(score_value / 10, 0.0), 1.0)
            )

        st.divider()
        st.subheader("📚 Strong & Weak Topics Analysis")

        topic_scores = {}

        for item in history:
            score = item.get("score")

            if score is None:
                score = extract_score(
                    item.get("evaluation", "")
                )

            if score is not None:
                topic = get_topic(
                    item.get("question", "")
                )

                topic_scores.setdefault(
                    topic, []
                ).append(float(score))

        topic_averages = {
            topic: sum(values) / len(values)
            for topic, values in topic_scores.items()
        }

        if topic_averages:
            st.write("**Topic-wise Average Scores**")

            for topic, avg in topic_averages.items():
                st.write(f"**{topic}: {avg:.1f}/10**")

                st.progress(
                    min(max(avg / 10, 0.0), 1.0)
                )

            strongest_topic = max(
                topic_averages,
                key=topic_averages.get
            )

            weakest_topic = min(
                topic_averages,
                key=topic_averages.get
            )

            st.divider()
            st.subheader("🏆 Topic Highlights")

            strong_col, weak_col = st.columns(2)

            with strong_col:
                st.metric(
                    "💪 Strongest Topic",
                    strongest_topic,
                    delta=(
                        f"{topic_averages[strongest_topic]:.1f}/10 average"
                    )
                )

            with weak_col:
                st.metric(
                    "📖 Needs More Practice",
                    weakest_topic,
                    delta=(
                        f"{topic_averages[weakest_topic]:.1f}/10 average"
                    ),
                    delta_color="inverse"
                )

            st.info(
                "Topic analysis is based on keywords found in interview questions."
            )

    else:
        col2.metric("Average Score", "N/A")
        col3.metric("Highest Score", "N/A")

else:
    st.info(
        "Complete a mock interview to see your dashboard."
    )


# ---------------- INTERVIEW HISTORY ----------------

st.divider()
st.header("📚 Interview History")

if history:

    for i, item in enumerate(reversed(history), 1):

        with st.expander(
            f"Question {i} - {item['role']}"
        ):
            st.write(
                "**Difficulty:**",
                item["difficulty"]
            )

            st.write(
                "**Question:**",
                item["question"]
            )

            st.write(
                "**Your Answer:**",
                item["answer"]
            )

            st.write("**AI Evaluation:**")
            st.markdown(item["evaluation"])

            score = item.get("score")

            if score is None:
                score = extract_score(
                    item.get("evaluation", "")
                )

            if score is not None:
                st.write(f"**Score:** {score}/10")

else:
    st.info("No interview history yet.")


# ---------------- USER PDF DOWNLOAD ----------------

st.divider()
st.header("📄 Download Interview Report")

if history:

    try:
        pdf_data = create_pdf(history, username)

        st.download_button(
            "Download PDF Report",
            data=pdf_data,
            file_name=f"{username}_Interview_Report.pdf",
            mime="application/pdf"
        )

    except Exception as e:
        st.error(f"PDF creation error: {e}")

else:
    st.info(
        "Complete an interview to download your report."
    )


# ---------------- FOOTER ----------------

st.divider()
st.write("Created by Elsha J E")
