# app.py - corrected complete file

import os
import json
import re
import shortuuid
import datetime
import csv
import io
from dotenv import load_dotenv
import logging

import google.generativeai as genai
from flask import (
    Flask, render_template, request, redirect, url_for, session, flash, abort,
    make_response, jsonify
)
from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager, UserMixin, login_user, logout_user, login_required,
    current_user
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

# --- App Configuration ---
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
load_dotenv()

app = Flask(__name__)

# Secret key: prefer env var, otherwise fallback (not for production)
app.config['SECRET_KEY'] = os.environ.get('FLASK_SECRET_KEY') or os.urandom(24)

# Database: use DATABASE_URL (Postgres on Render) if present, otherwise sqlite local DB
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///quiz_app.db')
# If using Heroku/Render with postgres, ensure the scheme is correct for SQLAlchemy (postgresql://)
# Many providers give "postgres://"; SQLAlchemy prefers "postgresql://"
if app.config['SQLALCHEMY_DATABASE_URI'].startswith("postgres://"):
    app.config['SQLALCHEMY_DATABASE_URI'] = app.config['SQLALCHEMY_DATABASE_URI'].replace("postgres://", "postgresql://", 1)

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'error'

# --- NEW: Game Constants ---
BASE_SCORE_PER_QUESTION = 10
BONUS_SCORE_PER_CORRECT = 5
STREAK_BONUS = 20  # Bonus points for a streak of 3+
STREAK_THRESHOLD = 3

# --- Gemini API Configuration ---
try:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY is empty or not found.")
    genai.configure(api_key=api_key)
    logger.info("Gemini API configured successfully")
except Exception as e:
    logger.error(f"Failed to configure Gemini API: {e}")
    # don't re-raise here to allow local dev without Gemini; functions using Gemini will log failures
    # raise

# --- Database Models ---

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # 'admin' or 'creator'
    quizzes = db.relationship('Quiz', backref='creator', lazy=True, cascade="all, delete-orphan")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Quiz(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    topic = db.Column(db.String(200), nullable=False)
    num_questions = db.Column(db.Integer, nullable=False)
    quiz_data = db.Column(db.Text, nullable=False)  # Stores the JSON of questions
    unique_code = db.Column(db.String(10), unique=True, nullable=False)
    show_scores_to_participant = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)
    creator_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    difficulty = db.Column(db.String(20), nullable=False, default='Medium')
    is_draft = db.Column(db.Boolean, default=True)

    # Quiz Time Span (Expiry)
    expiry_minutes = db.Column(db.Integer, default=60)  # Default to 60 minutes

    # Timestamp for when quiz is published (for expiry calculation)
    published_at = db.Column(db.DateTime, nullable=True)

    results = db.relationship('Result', backref='quiz', lazy=True, cascade="all, delete-orphan")

class Result(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey('quiz.id'), nullable=False)
    participant_name = db.Column(db.String(100), nullable=False)
    score = db.Column(db.Integer, nullable=False)  # bonus-adjusted score
    total = db.Column(db.Integer, nullable=False)  # max possible bonus score
    user_answers = db.Column(db.Text, nullable=False)  # Stores JSON of their answers
    submitted_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)
    feedback = db.relationship('Feedback', backref='result', uselist=False, lazy=True, cascade="all, delete-orphan")

    # Store the base score (number of correct questions)
    correct_count = db.Column(db.Integer, nullable=False, default=0)

class Feedback(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    result_id = db.Column(db.Integer, db.ForeignKey('result.id'), nullable=False, unique=True)
    rating = db.Column(db.Integer, nullable=False)
    suggestion = db.Column(db.Text, nullable=True)

# --- Flask-Login User Loader ---
@login_manager.user_loader
def load_user(user_id):
    try:
        return User.query.get(int(user_id))
    except Exception:
        return None

# --- AI Quiz Generation (Helper Functions) ---
def clean_json_response(response_text):
    if not response_text:
        return ""
    cleaned = re.sub(r'```json\s*', '', response_text)
    cleaned = re.sub(r'```\s*', '', cleaned)
    cleaned = cleaned.strip()
    # Try to extract first JSON array found
    json_match = re.search(r'(\[.*\])', cleaned, re.DOTALL)
    if json_match:
        cleaned = json_match.group(1)
    return cleaned

def validate_quiz_data(quiz_data, expected_count):
    if not isinstance(quiz_data, list):
        return False, "Quiz data is not a list"
    if len(quiz_data) == 0:
        return False, "Quiz data is empty"
    if expected_count is not None and len(quiz_data) != expected_count:
        return False, f"Quiz data count {len(quiz_data)} does not match expected {expected_count}"
    for i, item in enumerate(quiz_data):
        if not (isinstance(item, dict)
                and 'question' in item
                and 'options' in item
                and 'answer' in item
                and isinstance(item['options'], list)
                and len(item['options']) == 4
                and item['answer'] in item['options']):
            return False, f"Question {i+1} has an invalid structure"
    return True, "Valid"

def generate_quiz(topic, num_questions, difficulty):
    """
    Attempt to generate a quiz using the Gemini API.
    Returns a list of question dicts or None on failure.
    """
    try:
        if not os.environ.get("GEMINI_API_KEY"):
            logger.warning("GEMINI_API_KEY not configured; skipping AI generation.")
            return None

        # Use the configured model name you want; wrapping call in try/except
        model = genai.GenerativeModel('gemini-2.5-flash-preview-09-2025')
        prompt = f"""
You are a quiz generation expert.
Generate exactly {num_questions} {difficulty} difficulty multiple-choice questions on the topic: '{topic}'.
Each question must have exactly 4 options, and one of them must be the correct answer.
Provide the output strictly in the following JSON format (no other text):
[
    {{
        "question": "The question text?",
        "options": ["Option A", "Option B", "Option C", "Option D"],
        "answer": "The correct option text (must match exactly one of the options)"
    }}
]
"""
        logger.info(f"Generating quiz for topic: {topic}, diff: {difficulty}, num: {num_questions}")
        response = model.generate_content(prompt)
        # response may be object with .text — guard against None
        response_text = getattr(response, "text", None)
        if not response_text:
            logger.error("Empty response from Gemini API")
            return None

        cleaned_response = clean_json_response(response_text)
        quiz_data = json.loads(cleaned_response)
        is_valid, validation_message = validate_quiz_data(quiz_data, num_questions)
        if not is_valid:
            logger.error(f"Validation failed: {validation_message}")
            return None
        logger.info(f"Successfully generated {len(quiz_data)} questions")
        return quiz_data
    except Exception as e:
        logger.error(f"Error generating quiz: {e}")
        return None

# --- Auth Routes ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        if current_user.role == 'admin':
            return redirect(url_for('admin_dashboard'))
        else:
            return redirect(url_for('creator_dashboard'))
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(password):
            login_user(user)
            logger.info(f"User {email} logged in successfully.")
            if user.role == 'admin':
                return redirect(url_for('admin_dashboard'))
            else:
                return redirect(url_for('creator_dashboard'))
        else:
            flash("Invalid email or password.", "error")
            logger.warning(f"Failed login attempt for email: {email}")
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('creator_dashboard'))
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            flash('That email address is already in use. Please login.', 'error')
            return redirect(url_for('login'))
        if not password or len(password) < 8:
            flash('Password must be at least 8 characters long.', 'error')
            return render_template('register.html')
        new_user = User(email=email, role='creator')
        new_user.set_password(password)
        try:
            db.session.add(new_user)
            db.session.commit()
            login_user(new_user)
            logger.info(f"New creator registered and logged in: {email}")
            return redirect(url_for('creator_dashboard'))
        except Exception as e:
            db.session.rollback()
            logger.error(f"Error registering new user: {e}")
            flash('An error occurred during registration. Please try again.', 'error')
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logger.info(f"User {current_user.email} logged out.")
    logout_user()
    flash("You have been logged out.", "success")
    return redirect(url_for('index'))

# --- Participant Flow Routes ---

@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        quiz_code = request.form.get('quiz_code', '').strip().upper()
        quiz = Quiz.query.filter_by(unique_code=quiz_code, is_draft=False).first()

        if quiz:
            # Check for expiry only if published_at set and expiry_minutes > 0
            if quiz.expiry_minutes and quiz.expiry_minutes > 0:
                if not quiz.published_at:
                    flash("This quiz is not yet published properly.", "error")
                    return redirect(url_for('index'))
                expiry_time = quiz.published_at + datetime.timedelta(minutes=quiz.expiry_minutes)
                if datetime.datetime.utcnow() > expiry_time:
                    flash("This quiz code has expired.", "error")
                    return redirect(url_for('index'))

            session['quiz_id'] = quiz.id
            return redirect(url_for('participant_details'))
        else:
            flash("Invalid or expired quiz code. Please try again.", "error")
    return render_template('index.html')

@app.route('/participant-details', methods=['GET', 'POST'])
def participant_details():
    if 'quiz_id' not in session:
        flash("Please enter a quiz code first.", "error")
        return redirect(url_for('index'))
    if request.method == 'POST':
        participant_name = request.form.get('participant_name')
        if not participant_name:
            flash("Please enter your name.", "error")
            return redirect(url_for('participant_details'))
        session['participant_name'] = participant_name
        return redirect(url_for('take_quiz'))
    return render_template('participant_details.html')

@app.route('/quiz')
def take_quiz():
    if 'quiz_id' not in session or 'participant_name' not in session:
        flash("Please enter a quiz code and your name first.", "error")
        return redirect(url_for('index'))
    quiz = Quiz.query.get(session['quiz_id'])
    if not quiz or quiz.is_draft:
        flash("Quiz not found or is no longer available.", "error")
        session.clear()
        return redirect(url_for('index'))
    questions = json.loads(quiz.quiz_data)
    session['questions_data'] = questions
    return render_template('quiz.html', questions=questions, topic=quiz.topic)

@app.route('/submit', methods=['POST'])
def submit_quiz():
    questions = session.get('questions_data')
    quiz_id = session.get('quiz_id')
    participant_name = session.get('participant_name')
    if not all([questions, quiz_id, participant_name]):
        flash("Your session expired. Please start over.", "error")
        return redirect(url_for('index'))
    quiz = Quiz.query.get(quiz_id)
    if not quiz:
        flash("Quiz not found.", "error")
        session.clear()
        return redirect(url_for('index'))

    # Bonus and Streak Logic
    final_score = 0
    correct_count = 0
    max_possible_score = 0
    streak = 0
    user_answers = {}

    for i, question in enumerate(questions):
        user_answer = request.form.get(f'question-{i}')
        correct_answer = question.get('answer')
        is_correct = (user_answer == correct_answer)

        # Always add max possible per question
        max_possible_score += BASE_SCORE_PER_QUESTION + BONUS_SCORE_PER_CORRECT
        # add potential streak bonus if this question could be the third in streak (approximation)
        if i >= (STREAK_THRESHOLD - 1):
            max_possible_score += STREAK_BONUS

        if is_correct:
            correct_count += 1
            streak += 1
            final_score += BASE_SCORE_PER_QUESTION
            final_score += BONUS_SCORE_PER_CORRECT

            if streak >= STREAK_THRESHOLD:
                final_score += STREAK_BONUS
        else:
            streak = 0

        user_answers[i] = {
            'question': question.get('question'),
            'user_answer': user_answer,
            'correct_answer': correct_answer
        }

    try:
        result = Result(
            quiz_id=quiz.id,
            participant_name=participant_name,
            score=final_score,
            total=max_possible_score,
            correct_count=correct_count,
            user_answers=json.dumps(user_answers)
        )
        db.session.add(result)
        db.session.commit()
        session['result_id'] = result.id
        session['show_scores'] = quiz.show_scores_to_participant
        session.pop('questions_data', None)
        session.pop('participant_name', None)
        session.pop('quiz_id', None)
        return redirect(url_for('feedback'))
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error saving result: {e}")
        flash("An error occurred while submitting your score. Please try again.", "error")
        return redirect(url_for('take_quiz'))

@app.route('/feedback', methods=['GET', 'POST'])
def feedback():
    if 'result_id' not in session:
        flash("You must complete a quiz to leave feedback.", "error")
        return redirect(url_for('index'))
    if request.method == 'POST':
        rating = request.form.get('rating')
        suggestion = request.form.get('suggestion')
        if not rating:
            flash("Please provide a rating.", "error")
            return render_template('feedback.html')
        try:
            feedback_entry = Feedback(
                result_id=session['result_id'],
                rating=int(rating),
                suggestion=suggestion
            )
            db.session.add(feedback_entry)
            db.session.commit()
            return redirect(url_for('participant_result'))
        except Exception as e:
            db.session.rollback()
            logger.error(f"Error saving feedback: {e}")
            flash("An error occurred while submitting feedback.", "error")
            return redirect(url_for('feedback'))
    return render_template('feedback.html')

@app.route('/participant-result')
def participant_result():
    if 'result_id' not in session:
        flash("No result found. Please take a quiz first.", "error")
        return redirect(url_for('index'))
    result = Result.query.get(session['result_id'])
    show_scores = session.get('show_scores', False)
    if not result:
        flash("Could not retrieve your result.", "error")
        session.clear()
        return redirect(url_for('index'))

    leaderboard = Result.query.filter_by(quiz_id=result.quiz_id).order_by(Result.score.desc()).limit(5).all()

    user_answers = json.loads(result.user_answers) if result.user_answers else {}
    session.pop('result_id', None)
    session.pop('show_scores', None)
    return render_template(
        'participant_result.html',
        score=result.score,
        total=result.total,
        correct_count=result.correct_count,
        num_questions=result.quiz.num_questions,
        user_answers=user_answers,
        show_scores=show_scores,
        leaderboard=leaderboard
    )

# --- Creator Routes ---

@app.route('/creator/dashboard', methods=['GET'])
@login_required
def creator_dashboard():
    if current_user.role != 'creator':
        abort(403)
    draft_quizzes = Quiz.query.filter_by(creator_id=current_user.id, is_draft=True).order_by(Quiz.created_at.desc()).all()
    published_quizzes = Quiz.query.filter_by(creator_id=current_user.id, is_draft=False).order_by(Quiz.created_at.desc()).all()
    return render_template(
        'creator_dashboard.html',
        draft_quizzes=draft_quizzes,
        published_quizzes=published_quizzes,
        email=current_user.email
    )

@app.route('/creator/create', methods=['POST'])
@login_required
def create_quiz():
    if current_user.role != 'creator':
        abort(403)

    topic = request.form.get('topic')
    num_questions_str = request.form.get('num_questions')
    show_scores = request.form.get('show_scores') == 'on'
    difficulty = request.form.get('difficulty') or 'Medium'
    expiry_minutes_str = request.form.get('expiry_minutes')

    try:
        num_questions = int(num_questions_str)
        if not (1 <= num_questions <= 20):
            raise ValueError("Number of questions must be between 1 and 20.")
    except (ValueError, TypeError):
        flash("Please enter a valid number of questions (1-20).", "error")
        return redirect(url_for('creator_dashboard'))

    try:
        expiry_minutes = int(expiry_minutes_str) if expiry_minutes_str is not None and expiry_minutes_str != '' else 60
        if expiry_minutes < 0:
            raise ValueError("Expiry must be 0 or greater.")
    except (ValueError, TypeError):
        flash("Please enter a valid number for expiry minutes (0 for no expiry).", "error")
        return redirect(url_for('creator_dashboard'))

    if not topic:
        flash("Please provide a topic.", "error")
        return redirect(url_for('creator_dashboard'))

    quiz_data_list = generate_quiz(topic, num_questions, difficulty)
    if quiz_data_list is None:
        flash("Could not generate the quiz. The AI may have failed to return valid data or API key is missing.", "error")
        return redirect(url_for('creator_dashboard'))

    try:
        unique_code = shortuuid.uuid()[:6].upper()
        new_quiz = Quiz(
            topic=topic,
            num_questions=len(quiz_data_list),
            quiz_data=json.dumps(quiz_data_list),
            creator_id=current_user.id,
            unique_code=unique_code,
            show_scores_to_participant=show_scores,
            difficulty=difficulty,
            is_draft=True,
            expiry_minutes=expiry_minutes
        )
        db.session.add(new_quiz)
        db.session.commit()
        flash("Draft quiz created. Please review and edit before publishing.", "success")
        return redirect(url_for('edit_quiz', quiz_id=new_quiz.id))
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error saving quiz: {e}")
        flash("An error occurred saving the quiz to the database.", "error")
        return redirect(url_for('creator_dashboard'))

@app.route('/creator/edit/<int:quiz_id>', methods=['GET', 'POST'])
@login_required
def edit_quiz(quiz_id):
    if current_user.role != 'creator':
        abort(403)
    quiz = Quiz.query.get_or_404(quiz_id)
    if quiz.creator_id != current_user.id:
        abort(403)
    if not quiz.is_draft:
        flash("Cannot edit a published quiz.", "error")
        return redirect(url_for('creator_dashboard'))
    if request.method == 'POST':
        try:
            new_quiz_data = []
            num_questions = quiz.num_questions
            for i in range(num_questions):
                question_text = request.form.get(f'question-{i}')
                options = [
                    request.form.get(f'option-{i}-0'),
                    request.form.get(f'option-{i}-1'),
                    request.form.get(f'option-{i}-2'),
                    request.form.get(f'option-{i}-3'),
                ]
                answer_index = int(request.form.get(f'answer-{i}'))
                correct_answer = options[answer_index]
                if not all([question_text, all(options), correct_answer]):
                    raise ValueError(f"Incomplete data for question {i+1}")
                new_quiz_data.append({"question": question_text, "options": options, "answer": correct_answer})
            quiz.quiz_data = json.dumps(new_quiz_data)
            quiz.topic = request.form.get('topic') or quiz.topic
            db.session.commit()
            flash("Draft saved successfully!", "success")
        except Exception as e:
            db.session.rollback()
            logger.error(f"Error saving edited quiz: {e}")
            flash(f"An error occurred while saving: {e}", "error")
        return redirect(url_for('edit_quiz', quiz_id=quiz.id))
    quiz_data = json.loads(quiz.quiz_data)
    return render_template('edit_quiz.html', quiz=quiz, quiz_data=quiz_data)

@app.route('/creator/publish/<int:quiz_id>', methods=['POST'])
@login_required
def publish_quiz(quiz_id):
    if current_user.role != 'creator':
        abort(403)
    quiz = Quiz.query.get_or_404(quiz_id)
    if quiz.creator_id != current_user.id:
        abort(403)
    try:
        quiz.is_draft = False
        quiz.published_at = datetime.datetime.utcnow()
        db.session.commit()
        flash(f"Quiz published! Share this code: {quiz.unique_code}", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error publishing quiz: {e}")
        flash("An error occurred while publishing.", "error")
    return redirect(url_for('creator_dashboard'))

@app.route('/creator/results/<int:quiz_id>')
@login_required
def creator_results(quiz_id):
    if current_user.role != 'creator':
        abort(403)
    quiz = Quiz.query.get_or_404(quiz_id)
    if quiz.creator_id != current_user.id:
        abort(403)
    results = Result.query.filter_by(quiz_id=quiz.id).order_by(Result.score.desc()).all()
    return render_template('creator_results.html', quiz=quiz, results=results)

@app.route('/creator/results/download/<int:quiz_id>')
@login_required
def download_csv(quiz_id):
    if current_user.role != 'creator':
        abort(403)
    quiz = Quiz.query.get_or_404(quiz_id)
    if quiz.creator_id != current_user.id:
        abort(403)
    results = Result.query.filter_by(quiz_id=quiz.id).order_by(Result.score.desc()).all()
    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(['Participant', 'Correct Answers', 'Total Questions', 'Final Bonus Score', 'Max Possible Score', 'Submitted At', 'Rating (1-5)', 'Suggestion'])

    for result in results:
        rating = result.feedback.rating if result.feedback else 'N/A'
        suggestion = result.feedback.suggestion if result.feedback else 'N/A'
        writer.writerow([
            result.participant_name,
            result.correct_count,
            result.quiz.num_questions if result.quiz else 'N/A',
            result.score,
            result.total,
            result.submitted_at.strftime('%Y-%m-%d %H:%M:%S'),
            rating,
            suggestion
        ])
    output.seek(0)
    filename = secure_filename(f"quiz_results_{quiz.topic.replace(' ', '_')}.csv")
    response = make_response(output.getvalue())
    response.headers["Content-Disposition"] = f"attachment; filename={filename}"
    response.headers["Content-type"] = "text/csv"
    return response

@app.route('/creator/delete_quiz/<int:quiz_id>', methods=['POST'])
@login_required
def delete_quiz(quiz_id):
    if current_user.role != 'creator':
        abort(403)
    quiz = Quiz.query.get_or_404(quiz_id)
    if quiz.creator_id != current_user.id:
        abort(403)
    try:
        db.session.delete(quiz)
        db.session.commit()
        flash(f"Quiz '{quiz.topic}' has been deleted.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error deleting quiz: {e}")
        flash("An error occurred while deleting the quiz.", "error")
    return redirect(url_for('creator_dashboard'))

# --- Admin Routes ---

@app.route('/admin/dashboard')
@login_required
def admin_dashboard():
    if current_user.role != 'admin':
        abort(403)
    total_quizzes = Quiz.query.count()
    total_creators = User.query.filter_by(role='creator').count()
    total_participants = Result.query.count()
    all_feedback = db.session.query(Feedback, Result, Quiz).join(Result, Feedback.result_id == Result.id).join(Quiz, Result.quiz_id == Quiz.id).order_by(Feedback.id.desc()).all()
    topic_counts = db.session.query(Quiz.topic, db.func.count(Quiz.id)).group_by(Quiz.topic).order_by(db.func.count(Quiz.id).desc()).all()
    return render_template(
        'admin_dashboard.html',
        email=current_user.email,
        total_quizzes=total_quizzes,
        total_creators=total_creators,
        total_participants=total_participants,
        all_feedback=all_feedback,
        topic_counts=topic_counts
    )

@app.route('/admin/users')
@login_required
def admin_users():
    if current_user.role != 'admin':
        abort(403)
    creators = User.query.filter_by(role='creator').order_by(User.id.desc()).all()
    return render_template('admin_users.html', creators=creators)

@app.route('/admin/delete_user/<int:user_id>', methods=['POST'])
@login_required
def admin_delete_user(user_id):
    if current_user.role != 'admin':
        abort(403)
    user_to_delete = User.query.get_or_404(user_id)
    if user_to_delete.role == 'admin' or user_to_delete.id == current_user.id:
        flash("You cannot delete an admin account.", "error")
        return redirect(url_for('admin_users'))
    try:
        db.session.delete(user_to_delete)
        db.session.commit()
        flash(f"Creator '{user_to_delete.email}' and all their data have been deleted.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error deleting user: {e}")
        flash("An error occurred while deleting the user.", "error")
    return redirect(url_for('admin_users'))

@app.route('/admin/download-report')
@login_required
def admin_download_report():
    if current_user.role != 'admin':
        abort(403)

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        'Report Type', 'ID', 'Email', 'Role', 'Quiz Topic',
        'Participant Name', 'Correct Answers', 'Final Score',
        'Max Score', 'Submitted At', 'Rating', 'Suggestion'
    ])

    writer.writerow(['--- ALL CREATORS ---'])
    creators = User.query.filter_by(role='creator').all()
    for creator in creators:
        writer.writerow(['Creator', creator.id, creator.email, creator.role])

    writer.writerow(['--- ALL PARTICIPANT RESULTS ---'])
    results = db.session.query(Result, Quiz).join(Quiz).all()
    for result, quiz in results:
        writer.writerow([
            'Participant',
            result.id,
            '',  # No email for participant
            'Participant',
            quiz.topic if quiz else 'N/A',
            result.participant_name,
            result.correct_count,
            result.score,
            result.total,
            result.submitted_at.strftime('%Y-%m-%d %H:%M'),
            result.feedback.rating if result.feedback else 'N/A',
            result.feedback.suggestion if result.feedback else 'N/A'
        ])

    output.seek(0)
    response = make_response(output.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=full_platform_report.csv"
    response.headers["Content-type"] = "text/csv"
    return response

# --- Error Handlers ---
@app.errorhandler(403)
def forbidden(e):
    return render_template('error.html', title="Forbidden", message="You don't have permission to access this page."), 403

@app.errorhandler(404)
def not_found(e):
    return render_template('error.html', title="Not Found", message="This page doesn't exist."), 404

@app.errorhandler(500)
def internal_error(e):
    return render_template('error.html', title="Internal Error", message="Something went wrong on our end."), 500

# --- Database Setup (Run Once) ---
def create_initial_users():
    with app.app_context():
        db.create_all()
        if not User.query.filter_by(email='admin@quiz.com').first():
            admin_user = User(email='admin@quiz.com', role='admin')
            admin_user.set_password('admin123')  # change this in production
            db.session.add(admin_user)
            logger.info("Default admin user created with email 'admin@quiz.com' and password 'admin123'.")
            db.session.commit()

# --- Main Execution ---
if __name__ == '__main__':
    # Create DB and default admin if not present
    create_initial_users()
    # Bind to host 0.0.0.0 and use PORT env var (Render/HEROKU)
    port = int(os.environ.get('PORT', 5000))
    debug_mode = os.environ.get('FLASK_DEBUG', 'False').lower() in ('1', 'true', 'yes')
    app.run(host='0.0.0.0', port=port, debug=debug_mode)
