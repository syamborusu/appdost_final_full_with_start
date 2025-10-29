from flask import Flask, render_template, request, redirect, url_for, session, g, jsonify, flash, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///appdost.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = 'change_this_secret_key'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024  # 5 MB limit

db = SQLAlchemy(app)

# Models
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    posts = db.relationship('Post', backref='user', lazy=True)

class Post(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    image = db.Column(db.String(300), nullable=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    likes = db.relationship('Like', backref='post', lazy=True, cascade="all, delete-orphan")
    comments = db.relationship('Comment', backref='post', lazy=True, cascade="all, delete-orphan")

class Like(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, nullable=False)
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'), nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, nullable=False)
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'), nullable=False)
    text = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

# Helpers
@app.before_request
def load_user():
    g.user = None
    if 'user_id' in session:
        g.user = User.query.get(session['user_id'])

def allowed_file(filename):
    if not filename:
        return False
    allowed = {'png','jpg','jpeg','gif'}
    return '.' in filename and filename.rsplit('.',1)[1].lower() in allowed

def init_db():
    with app.app_context():
        db.create_all()

# Routes
@app.route('/')
def index():
    posts = Post.query.order_by(Post.timestamp.desc()).all()
    users = User.query.order_by(User.name).all()
    return render_template('index.html', posts=posts, users=users, User=User)


@app.route('/myposts')
def myposts():
    if not g.user:
        return redirect(url_for('login'))
    posts = Post.query.filter_by(user_id=g.user.id).order_by(Post.timestamp.desc()).all()
    return render_template('myposts.html', posts=posts)

@app.route('/signup', methods=['GET','POST'])
def signup():
    if request.method == 'POST':
        name = request.form.get('name','').strip()
        email = request.form.get('email','').strip().lower()
        pw = request.form.get('password','')
        if not name or not email or not pw:
            return render_template('signup.html', error='Fill all fields')
        if User.query.filter_by(email=email).first():
            return render_template('signup.html', error='Email already registered')
        user = User(name=name, email=email, password=generate_password_hash(pw))
        db.session.add(user)
        db.session.commit()
        session['user_id'] = user.id
        return redirect(url_for('index'))
    return render_template('signup.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email','').strip().lower()
        pw = request.form.get('password','')
        user = User.query.filter_by(email=email).first()
        if not user or not check_password_hash(user.password, pw):
            return render_template('login.html', error='Invalid credentials')
        session['user_id'] = user.id
        return redirect(url_for('index'))
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    return redirect(url_for('index'))

@app.route('/create', methods=['POST'])
def create_post():
    if not g.user:
        return redirect(url_for('login'))
    content = request.form.get('content','').strip()
    if not content and 'image' not in request.files:
        flash('Post cannot be empty')
        return redirect(url_for('index'))
    image_file = request.files.get('image')
    filename = None
    if image_file and allowed_file(image_file.filename):
        filename = secure_filename(f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{image_file.filename}")
        image_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        image_file.save(image_path)
    p = Post(content=content or '', image=filename, user_id=g.user.id)
    db.session.add(p)
    db.session.commit()
    return redirect(url_for('index'))

@app.route('/delete/<int:post_id>', methods=['POST'])
def delete_post(post_id):
    if not g.user:
        return redirect(url_for('login'))
    p = Post.query.get_or_404(post_id)
    if p.user_id != g.user.id:
        return redirect(url_for('index'))
    # delete image file if exists
    if p.image:
        try:
            os.remove(os.path.join(app.config['UPLOAD_FOLDER'], p.image))
        except Exception:
            pass
    db.session.delete(p)
    db.session.commit()
    return redirect(request.referrer or url_for('index'))

@app.route('/edit/<int:post_id>', methods=['GET','POST'])
def edit_post(post_id):
    if not g.user:
        return redirect(url_for('login'))
    p = Post.query.get_or_404(post_id)
    if p.user_id != g.user.id:
        return redirect(url_for('index'))
    if request.method == 'POST':
        content = request.form.get('content','').strip()
        if not content:
            return render_template('edit.html', post=p, error='Post cannot be empty')
        p.content = content
        db.session.commit()
        return redirect(url_for('index'))
    return render_template('edit.html', post=p)

@app.route('/like/<int:post_id>', methods=['POST'])
def like(post_id):
    if not g.user:
        return jsonify({'error':'login required'}), 401
    p = Post.query.get_or_404(post_id)
    existing = Like.query.filter_by(user_id=g.user.id, post_id=post_id).first()
    if existing:
        db.session.delete(existing)
        db.session.commit()
        return jsonify({'status':'unliked','count': len(p.likes)})
    l = Like(user_id=g.user.id, post_id=post_id)
    db.session.add(l)
    db.session.commit()
    return jsonify({'status':'liked','count': len(p.likes)})

@app.route('/comment/<int:post_id>', methods=['POST'])
def comment(post_id):
    if not g.user:
        return redirect(url_for('login'))
    text = request.form.get('text','').strip()
    if not text:
        return redirect(url_for('index'))
    c = Comment(user_id=g.user.id, post_id=post_id, text=text)
    db.session.add(c)
    db.session.commit()
    return redirect(request.referrer or url_for('index'))

@app.route('/profile/<int:user_id>')
def profile(user_id):
    user = User.query.get_or_404(user_id)
    posts = Post.query.filter_by(user_id=user.id).order_by(Post.timestamp.desc()).all()
    return render_template('profile.html', user=user, posts=posts)

@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
