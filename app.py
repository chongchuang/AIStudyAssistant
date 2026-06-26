from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import os
from datetime import datetime, timedelta

app = Flask(__name__, template_folder='app/templates', static_folder='app/static')
app.secret_key = os.environ.get('SECRET_KEY') or 'a2d7f9b3e1c4h6j8k0l1m2n3o4p5q6r7s8t9u0v1w2x3y4z5'
basedir = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'instance', 'ai_study_assistant.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['JSON_AS_ASCII'] = False
app.config['UPLOAD_FOLDER'] = os.path.join(basedir, 'app', 'static', 'uploads', 'avatars')
app.config['MAX_CONTENT_LENGTH'] = 2 * 1024 * 1024
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'gif'}

db = SQLAlchemy(app)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    avatar = db.Column(db.String(255))

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class ChatMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    content = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.now)

    user = db.relationship('User', backref=db.backref('messages', lazy=True))


class StudyPlan(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    category = db.Column(db.String(50), default='学习')
    plan_date = db.Column(db.Date, nullable=False)
    plan_time = db.Column(db.String(20))
    completed = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.now)

    user = db.relationship('User', backref=db.backref('plans', lazy=True))


class StudyNote(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text)
    category = db.Column(db.String(50), default='默认')
    tags = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    user = db.relationship('User', backref=db.backref('notes', lazy=True))


class StudyRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    date = db.Column(db.Date, nullable=False)
    duration_minutes = db.Column(db.Integer, nullable=False)
    subject = db.Column(db.String(100), default='其他')
    created_at = db.Column(db.DateTime, default=datetime.now)

    user = db.relationship('User', backref=db.backref('records', lazy=True))


class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    teacher = db.Column(db.String(100))
    classroom = db.Column(db.String(100))
    day_of_week = db.Column(db.Integer, nullable=False)
    start_period = db.Column(db.Integer, nullable=False)
    end_period = db.Column(db.Integer, nullable=False)
    color = db.Column(db.String(20), default='#667eea')
    remark = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.now)

    user = db.relationship('User', backref=db.backref('courses', lazy=True))

with app.app_context():
    db.create_all()

@app.route('/')
def home():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    user = User.query.get(session['user_id'])
    today_date = datetime.now().strftime('%Y年%m月%d日 %A')
    
    today = datetime.now().date()
    today_plans = StudyPlan.query.filter_by(user_id=user.id, plan_date=today).order_by(StudyPlan.plan_time).all()
    today_plan_count = len(today_plans)
    today_completed_count = sum(1 for p in today_plans if p.completed)
    
    today_weekday = datetime.now().weekday() + 1
    today_courses = Course.query.filter_by(user_id=user.id, day_of_week=today_weekday).order_by(Course.start_period).all()
    today_course_count = len(today_courses)
    
    recent_notes = StudyNote.query.filter_by(user_id=user.id).order_by(StudyNote.updated_at.desc()).limit(3).all()
    
    total_plans = StudyPlan.query.filter_by(user_id=user.id).count()
    total_completed = StudyPlan.query.filter_by(user_id=user.id, completed=True).count()
    total_notes_count = StudyNote.query.filter_by(user_id=user.id).count()
    
    study_dates = db.session.query(StudyRecord.date).filter(StudyRecord.user_id == user.id).distinct().all()
    study_days = len(study_dates)
    
    today_duration = db.session.query(db.func.sum(StudyRecord.duration_minutes)).filter(
        StudyRecord.user_id == user.id,
        StudyRecord.date == today
    ).scalar() or 0
    today_duration_hours = round(today_duration / 60, 1)
    
    completion_rate = round((total_completed / total_plans * 100) if total_plans > 0 else 0)
    
    category_stats = db.session.query(
        StudyPlan.category,
        db.func.count(StudyPlan.id).label('total'),
        db.func.sum(db.case((StudyPlan.completed == True, 1), else_=0)).label('completed')
    ).filter(StudyPlan.user_id == user.id).group_by(StudyPlan.category).all()
    
    progress_data = []
    for cat in category_stats:
        rate = round((cat.completed / cat.total * 100) if cat.total > 0 else 0)
        progress_data.append({
            'name': cat.category or '未分类',
            'total': cat.total,
            'completed': cat.completed,
            'rate': rate
        })
    
    days = 7
    trend_dates = []
    trend_durations = []
    for i in range(days - 1, -1, -1):
        date = (datetime.now() - timedelta(days=i)).date()
        trend_dates.append(date.strftime('%m-%d'))
        duration = db.session.query(db.func.sum(StudyRecord.duration_minutes)).filter(
            StudyRecord.user_id == user.id,
            StudyRecord.date == date
        ).scalar() or 0
        trend_durations.append(round(duration / 60, 1))
    
    return render_template('home.html', user=user, today_date=today_date, 
                           today_plans=today_plans, recent_notes=recent_notes,
                           study_days=study_days, total_completed=total_completed,
                           total_notes=total_notes_count, trend_dates=trend_dates,
                           trend_durations=trend_durations,
                           today_plan_count=today_plan_count,
                           today_completed_count=today_completed_count,
                           today_duration_hours=today_duration_hours,
                           completion_rate=completion_rate,
                           progress_data=progress_data,
                           today_course_count=today_course_count,
                           today_courses=today_courses)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username'].strip()
        email = request.form['email'].strip()
        password = request.form['password']
        confirm_password = request.form['confirm_password']
        
        if not username or not email or not password:
            flash('所有字段都必须填写', 'danger')
            return render_template('register.html')
        
        if len(password) < 6:
            flash('密码长度至少6位', 'danger')
            return render_template('register.html')
        
        if password != confirm_password:
            flash('两次输入的密码不一致', 'danger')
            return render_template('register.html')
        
        if User.query.filter_by(username=username).first():
            flash('用户名已被注册', 'danger')
            return render_template('register.html')
        
        if User.query.filter_by(email=email).first():
            flash('邮箱已被注册', 'danger')
            return render_template('register.html')
        
        new_user = User(username=username, email=email)
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()
        
        flash('注册成功！请登录', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        
        if user and user.check_password(password):
            session['user_id'] = user.id
            session['username'] = user.username
            flash('登录成功！', 'success')
            return redirect(url_for('home'))
        else:
            flash('用户名或密码错误', 'danger')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    session.pop('username', None)
    flash('已成功退出登录', 'success')
    return redirect(url_for('login'))


@app.route('/ai-assistant')
def ai_assistant():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    user = User.query.get(session['user_id'])
    messages = ChatMessage.query.filter_by(user_id=user.id).order_by(ChatMessage.timestamp).all()
    return render_template('ai_assistant.html', user=user, messages=messages)


@app.route('/api/chat', methods=['POST'])
def api_chat():
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    data = request.get_json()
    user_message = data.get('message', '').strip()
    
    if not user_message:
        return jsonify({'error': '消息不能为空'}), 400
    
    user_id = session['user_id']
    user = User.query.get(user_id)
    
    user_msg = ChatMessage(user_id=user_id, role='user', content=user_message)
    db.session.add(user_msg)
    db.session.commit()
    
    ai_response = get_ai_response(user_message)
    
    ai_msg = ChatMessage(user_id=user_id, role='assistant', content=ai_response)
    db.session.add(ai_msg)
    db.session.commit()
    
    return jsonify({
        'user_message': user_message,
        'ai_response': ai_response,
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    })


def get_ai_response(user_message):
    # TODO: 在此处接入真实的 AI API
    # 目前使用模拟回答，根据关键词返回不同的回复
    
    message = user_message.lower()
    
    if 'python' in message or '编程' in message or '代码' in message:
        return "关于 Python 编程，我可以帮助你理解各种概念。比如：\n\n1. **变量和数据类型**：Python 支持 int、float、str、list、dict 等\n2. **控制流**：if-else、for 循环、while 循环\n3. **函数**：def 定义函数，支持参数和返回值\n\n你有具体想了解的内容吗？"
    
    if '机器学习' in message or 'ml' in message or '深度学习' in message or 'ai' in message:
        return "机器学习是人工智能的核心领域！常见的学习方向包括：\n\n1. **监督学习**：回归、分类（线性回归、决策树、神经网络）\n2. **无监督学习**：聚类、降维（K-Means、PCA）\n3. **强化学习**：智能体与环境交互学习\n\n建议先掌握 Python 和数学基础（线性代数、概率论）。"
    
    if '学习计划' in message or '计划' in message or '安排' in message:
        return "制定学习计划很重要！以下是一些建议：\n\n1. **明确目标**：确定你想学习什么技能\n2. **分解任务**：将大目标分解为小任务\n3. **设定时间**：为每个任务分配时间\n4. **定期回顾**：检查进度并调整计划\n\n需要我帮你制定详细的学习计划吗？"
    
    if '英语' in message or '单词' in message or '词汇' in message:
        return "英语学习需要坚持！推荐方法：\n\n1. **每天背诵**：使用记忆曲线工具（如 Anki）\n2. **多听多说**：看美剧、听播客\n3. **阅读写作**：读英文文章，尝试写日记\n4. **使用场景**：尽量在实际中运用\n\n需要推荐一些学习资源吗？"
    
    if '你好' in message or 'hello' in message or 'hi' in message:
        return "你好！👋 我是你的 AI 学习助手。有什么我可以帮你的吗？\n\n你可以问我关于：\n- Python 编程问题\n- 机器学习/深度学习\n- 学习计划制定\n- 英语学习建议\n- 或者任何学习相关的话题"
    
    if '帮助' in message or '功能' in message or '能做什么' in message:
        return "我可以帮助你：\n\n🔧 **编程帮助**\n- Python 语法解释\n- 代码问题排查\n- 算法思路分析\n\n📚 **学习指导**\n- 学习计划制定\n- 课程推荐\n- 学习方法建议\n\n🤖 **AI 知识**\n- 机器学习概念\n- 深度学习原理\n- AI 最新动态\n\n💬 **其他**\n- 英语学习\n- 笔记整理\n- 学习激励\n\n随便问吧！"
    
    # 默认回复
    return "感谢你的提问！😊 这是一个很好的问题。\n\n关于学习，我可以给你一些通用建议：\n\n1. **保持好奇心**：不断探索新知识\n2. **多实践**：理论结合实践才能真正掌握\n3. **不怕犯错**：错误是学习的一部分\n4. **坚持学习**：每天进步一点点\n\n如果你有更具体的问题，我可以给你更详细的解答！"


@app.route('/study-plan')
def study_plan():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    user = User.query.get(session['user_id'])
    return render_template('study_plan.html', user=user)


@app.route('/api/study-plans', methods=['GET'])
def api_get_plans():
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    user_id = session['user_id']
    plans = StudyPlan.query.filter_by(user_id=user_id).order_by(StudyPlan.plan_date, StudyPlan.plan_time).all()
    
    result = []
    for plan in plans:
        result.append({
            'id': plan.id,
            'title': plan.title,
            'description': plan.description or '',
            'category': plan.category or '学习',
            'plan_date': plan.plan_date.strftime('%Y-%m-%d'),
            'plan_time': plan.plan_time or '',
            'completed': plan.completed,
            'created_at': plan.created_at.strftime('%Y-%m-%d %H:%M:%S')
        })
    
    return jsonify(result)


@app.route('/api/study-plans', methods=['POST'])
def api_add_plan():
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    data = request.get_json()
    title = data.get('title', '').strip()
    description = data.get('description', '').strip()
    category = data.get('category', '学习').strip()
    plan_date = data.get('plan_date', '')
    plan_time = data.get('plan_time', '').strip()
    
    if not title:
        return jsonify({'error': '标题不能为空'}), 400
    
    if not plan_date:
        return jsonify({'error': '日期不能为空'}), 400
    
    try:
        plan_date_obj = datetime.strptime(plan_date, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'error': '日期格式不正确'}), 400
    
    user_id = session['user_id']
    plan = StudyPlan(
        user_id=user_id,
        title=title,
        description=description,
        category=category,
        plan_date=plan_date_obj,
        plan_time=plan_time
    )
    db.session.add(plan)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'plan': {
            'id': plan.id,
            'title': plan.title,
            'description': plan.description or '',
            'plan_date': plan.plan_date.strftime('%Y-%m-%d'),
            'plan_time': plan.plan_time or '',
            'completed': plan.completed
        }
    })


@app.route('/api/study-plans/<int:plan_id>', methods=['PUT'])
def api_update_plan(plan_id):
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    data = request.get_json()
    title = data.get('title', '').strip()
    description = data.get('description', '').strip()
    category = data.get('category', '学习').strip()
    plan_date = data.get('plan_date', '')
    plan_time = data.get('plan_time', '').strip()
    
    if not title:
        return jsonify({'error': '标题不能为空'}), 400
    
    if not plan_date:
        return jsonify({'error': '日期不能为空'}), 400
    
    try:
        plan_date_obj = datetime.strptime(plan_date, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'error': '日期格式不正确'}), 400
    
    user_id = session['user_id']
    plan = StudyPlan.query.filter_by(id=plan_id, user_id=user_id).first()
    
    if not plan:
        return jsonify({'error': '计划不存在'}), 404
    
    plan.title = title
    plan.description = description
    plan.category = category
    plan.plan_date = plan_date_obj
    plan.plan_time = plan_time
    db.session.commit()
    
    return jsonify({
        'success': True,
        'plan': {
            'id': plan.id,
            'title': plan.title,
            'description': plan.description or '',
            'plan_date': plan.plan_date.strftime('%Y-%m-%d'),
            'plan_time': plan.plan_time or '',
            'completed': plan.completed
        }
    })


@app.route('/api/study-plans/<int:plan_id>/complete', methods=['PUT'])
def api_toggle_complete(plan_id):
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    user_id = session['user_id']
    plan = StudyPlan.query.filter_by(id=plan_id, user_id=user_id).first()
    
    if not plan:
        return jsonify({'error': '计划不存在'}), 404
    
    plan.completed = not plan.completed
    db.session.commit()
    
    return jsonify({
        'success': True,
        'completed': plan.completed
    })


@app.route('/api/study-plans/<int:plan_id>', methods=['DELETE'])
def api_delete_plan(plan_id):
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    user_id = session['user_id']
    plan = StudyPlan.query.filter_by(id=plan_id, user_id=user_id).first()
    
    if not plan:
        return jsonify({'error': '计划不存在'}), 404
    
    db.session.delete(plan)
    db.session.commit()
    
    return jsonify({'success': True})


@app.route('/notes')
def notes():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    user = User.query.get(session['user_id'])
    return render_template('notes.html', user=user)


@app.route('/api/notes', methods=['GET'])
def api_get_notes():
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    user_id = session['user_id']
    search_query = request.args.get('search', '').strip()
    
    if search_query:
        notes = StudyNote.query.filter(
            StudyNote.user_id == user_id,
            (StudyNote.title.contains(search_query)) | 
            (StudyNote.content.contains(search_query)) |
            (StudyNote.tags.contains(search_query))
        ).order_by(StudyNote.updated_at.desc()).all()
    else:
        notes = StudyNote.query.filter_by(user_id=user_id).order_by(StudyNote.updated_at.desc()).all()
    
    result = []
    for note in notes:
        result.append({
            'id': note.id,
            'title': note.title,
            'content': note.content or '',
            'category': note.category or '默认',
            'tags': note.tags or '',
            'created_at': note.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            'updated_at': note.updated_at.strftime('%Y-%m-%d %H:%M:%S')
        })
    
    return jsonify(result)


@app.route('/api/notes', methods=['POST'])
def api_add_note():
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    data = request.get_json()
    title = data.get('title', '').strip()
    content = data.get('content', '').strip()
    category = data.get('category', '默认').strip()
    tags = data.get('tags', '').strip()
    
    if not title:
        return jsonify({'error': '标题不能为空'}), 400
    
    user_id = session['user_id']
    note = StudyNote(
        user_id=user_id,
        title=title,
        content=content,
        category=category,
        tags=tags
    )
    db.session.add(note)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'note': {
            'id': note.id,
            'title': note.title,
            'content': note.content or '',
            'category': note.category,
            'tags': note.tags or '',
            'created_at': note.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            'updated_at': note.updated_at.strftime('%Y-%m-%d %H:%M:%S')
        }
    })


@app.route('/api/notes/<int:note_id>', methods=['PUT'])
def api_update_note(note_id):
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    data = request.get_json()
    title = data.get('title', '').strip()
    content = data.get('content', '').strip()
    category = data.get('category', '默认').strip()
    tags = data.get('tags', '').strip()
    
    if not title:
        return jsonify({'error': '标题不能为空'}), 400
    
    user_id = session['user_id']
    note = StudyNote.query.filter_by(id=note_id, user_id=user_id).first()
    
    if not note:
        return jsonify({'error': '笔记不存在'}), 404
    
    note.title = title
    note.content = content
    note.category = category
    note.tags = tags
    db.session.commit()
    
    return jsonify({
        'success': True,
        'note': {
            'id': note.id,
            'title': note.title,
            'content': note.content or '',
            'category': note.category,
            'tags': note.tags or '',
            'created_at': note.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            'updated_at': note.updated_at.strftime('%Y-%m-%d %H:%M:%S')
        }
    })


@app.route('/api/notes/<int:note_id>', methods=['DELETE'])
def api_delete_note(note_id):
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    user_id = session['user_id']
    note = StudyNote.query.filter_by(id=note_id, user_id=user_id).first()
    
    if not note:
        return jsonify({'error': '笔记不存在'}), 404
    
    db.session.delete(note)
    db.session.commit()
    
    return jsonify({'success': True})


@app.route('/api/notes/categories', methods=['GET'])
def api_get_categories():
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    user_id = session['user_id']
    categories = StudyNote.query.filter_by(user_id=user_id).with_entities(StudyNote.category).distinct().all()
    result = [cat[0] for cat in categories if cat[0]]
    result = ['默认'] + [c for c in result if c != '默认']
    return jsonify(result)


@app.route('/statistics')
def statistics():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    user = User.query.get(session['user_id'])
    return render_template('statistics.html', user=user)


@app.route('/api/stats/summary', methods=['GET'])
def api_stats_summary():
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    user_id = session['user_id']
    today = datetime.now().date()
    
    today_duration = db.session.query(db.func.sum(StudyRecord.duration_minutes)).filter(
        StudyRecord.user_id == user_id,
        StudyRecord.date == today
    ).scalar() or 0
    
    today_completed = StudyPlan.query.filter(
        StudyPlan.user_id == user_id,
        StudyPlan.plan_date == today,
        StudyPlan.completed == True
    ).count()
    
    total_notes = StudyNote.query.filter_by(user_id=user_id).count()
    
    total_plans = StudyPlan.query.filter_by(user_id=user_id).count()
    total_completed = StudyPlan.query.filter_by(user_id=user_id, completed=True).count()
    completion_rate = round((total_completed / total_plans) * 100) if total_plans > 0 else 0
    
    return jsonify({
        'today_duration': today_duration,
        'today_completed': today_completed,
        'total_notes': total_notes,
        'completion_rate': completion_rate
    })


@app.route('/api/stats/trend', methods=['GET'])
def api_stats_trend():
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    user_id = session['user_id']
    days = 7
    dates = []
    durations = []
    completions = []
    
    for i in range(days - 1, -1, -1):
        date = (datetime.now() - timedelta(days=i)).date()
        dates.append(date.strftime('%m-%d'))
        
        duration = db.session.query(db.func.sum(StudyRecord.duration_minutes)).filter(
            StudyRecord.user_id == user_id,
            StudyRecord.date == date
        ).scalar() or 0
        durations.append(duration)
        
        completed = StudyPlan.query.filter(
            StudyPlan.user_id == user_id,
            StudyPlan.plan_date == date,
            StudyPlan.completed == True
        ).count()
        completions.append(completed)
    
    return jsonify({
        'dates': dates,
        'durations': durations,
        'completions': completions
    })


@app.route('/api/stats/distribution', methods=['GET'])
def api_stats_distribution():
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    user_id = session['user_id']
    
    plan_distribution = db.session.query(
        StudyPlan.category,
        db.func.count(StudyPlan.id)
    ).filter(StudyPlan.user_id == user_id).group_by(StudyPlan.category).all()
    
    record_distribution = db.session.query(
        StudyRecord.subject,
        db.func.sum(StudyRecord.duration_minutes)
    ).filter(StudyRecord.user_id == user_id).group_by(StudyRecord.subject).all()
    
    plan_result = []
    for category, count in plan_distribution:
        plan_result.append({'name': category or '未分类', 'value': count})
    
    record_result = []
    for subject, duration in record_distribution:
        record_result.append({'name': subject or '其他', 'value': duration})
    
    return jsonify({
        'plan_distribution': plan_result,
        'record_distribution': record_result
    })


@app.route('/api/study-records', methods=['POST'])
def api_add_study_record():
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    data = request.get_json()
    duration_minutes = data.get('duration_minutes', 0)
    subject = data.get('subject', '其他').strip()
    date_str = data.get('date', '')
    
    if duration_minutes <= 0:
        return jsonify({'error': '学习时长必须大于0'}), 400
    
    try:
        if date_str:
            date_obj = datetime.strptime(date_str, '%Y-%m-%d').date()
        else:
            date_obj = datetime.now().date()
    except ValueError:
        return jsonify({'error': '日期格式不正确'}), 400
    
    user_id = session['user_id']
    record = StudyRecord(
        user_id=user_id,
        date=date_obj,
        duration_minutes=duration_minutes,
        subject=subject
    )
    db.session.add(record)
    db.session.commit()
    
    return jsonify({'success': True})


@app.route('/settings')
def settings():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    user = User.query.get(session['user_id'])
    return render_template('settings.html', user=user)


@app.route('/update-profile', methods=['POST'])
def update_profile():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    user_id = session['user_id']
    user = User.query.get(user_id)
    
    new_username = request.form.get('username', '').strip()
    new_email = request.form.get('email', '').strip()
    
    if not new_username or not new_email:
        flash('用户名和邮箱不能为空', 'danger')
        return redirect(url_for('settings'))
    
    if User.query.filter(User.id != user_id, User.username == new_username).first():
        flash('用户名已被使用', 'danger')
        return redirect(url_for('settings'))
    
    if User.query.filter(User.id != user_id, User.email == new_email).first():
        flash('邮箱已被使用', 'danger')
        return redirect(url_for('settings'))
    
    user.username = new_username
    user.email = new_email
    db.session.commit()
    
    session['username'] = new_username
    flash('账号信息更新成功', 'success')
    return redirect(url_for('settings'))


@app.route('/update-avatar', methods=['POST'])
def update_avatar():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    user_id = session['user_id']
    user = User.query.get(user_id)
    
    def allowed_file(filename):
        return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']
    
    if 'avatar_file' in request.files:
        file = request.files['avatar_file']
        if file.filename != '':
            if allowed_file(file.filename):
                filename = secure_filename(f"{user_id}_{datetime.now().strftime('%Y%m%d%H%M%S')}_{file.filename}")
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(filepath)
                user.avatar = f"/static/uploads/avatars/{filename}"
                db.session.commit()
                flash('头像上传成功', 'success')
            else:
                flash('只支持 png、jpg、jpeg、gif 格式的图片', 'danger')
            return redirect(url_for('settings'))
    
    avatar_url = request.form.get('avatar_url', '').strip()
    if avatar_url:
        user.avatar = avatar_url
        db.session.commit()
        flash('头像更新成功', 'success')
    else:
        flash('请选择文件或输入头像 URL', 'danger')
    
    return redirect(url_for('settings'))


@app.route('/remove-avatar', methods=['POST'])
def remove_avatar():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    user_id = session['user_id']
    user = User.query.get(user_id)
    
    user.avatar = None
    db.session.commit()
    flash('头像已删除', 'success')
    
    return redirect(url_for('settings'))


@app.route('/change-password', methods=['POST'])
def change_password():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    user_id = session['user_id']
    user = User.query.get(user_id)
    
    current_password = request.form.get('current_password', '')
    new_password = request.form.get('new_password', '')
    confirm_password = request.form.get('confirm_password', '')
    
    if not current_password or not new_password or not confirm_password:
        flash('请填写所有密码字段', 'danger')
        return redirect(url_for('settings'))
    
    if not user.check_password(current_password):
        flash('当前密码不正确', 'danger')
        return redirect(url_for('settings'))
    
    if new_password != confirm_password:
        flash('新密码和确认密码不一致', 'danger')
        return redirect(url_for('settings'))
    
    if len(new_password) < 6:
        flash('密码长度至少为6位', 'danger')
        return redirect(url_for('settings'))
    
    user.set_password(new_password)
    db.session.commit()
    flash('密码修改成功', 'success')
    
    return redirect(url_for('settings'))


@app.route('/schedule')
def schedule():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    user = User.query.get(session['user_id'])
    return render_template('schedule.html', user=user)


@app.route('/api/courses', methods=['GET'])
def api_get_courses():
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    user_id = session['user_id']
    courses = Course.query.filter_by(user_id=user_id).all()
    
    result = []
    for course in courses:
        result.append({
            'id': course.id,
            'name': course.name,
            'teacher': course.teacher or '',
            'classroom': course.classroom or '',
            'day_of_week': course.day_of_week,
            'start_period': course.start_period,
            'end_period': course.end_period,
            'color': course.color,
            'remark': course.remark or ''
        })
    
    return jsonify(result)


@app.route('/api/courses', methods=['POST'])
def api_add_course():
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    data = request.get_json()
    name = data.get('name', '').strip()
    teacher = data.get('teacher', '').strip()
    classroom = data.get('classroom', '').strip()
    day_of_week = data.get('day_of_week', 0)
    start_period = data.get('start_period', 0)
    end_period = data.get('end_period', 0)
    color = data.get('color', '#667eea')
    remark = data.get('remark', '').strip()
    
    if not name:
        return jsonify({'error': '课程名称不能为空'}), 400
    
    if day_of_week < 1 or day_of_week > 7:
        return jsonify({'error': '星期选择无效'}), 400
    
    if start_period < 1 or end_period < start_period:
        return jsonify({'error': '节次设置无效'}), 400
    
    user_id = session['user_id']
    
    conflicting_course = Course.query.filter(
        Course.user_id == user_id,
        Course.day_of_week == day_of_week,
        Course.start_period < end_period,
        Course.end_period > start_period
    ).first()
    
    if conflicting_course:
        return jsonify({
            'error': f'课程冲突！{conflicting_course.name} 已安排在第 {conflicting_course.start_period}-{conflicting_course.end_period} 节'
        }), 409
    
    course = Course(
        user_id=user_id,
        name=name,
        teacher=teacher,
        classroom=classroom,
        day_of_week=day_of_week,
        start_period=start_period,
        end_period=end_period,
        color=color,
        remark=remark
    )
    db.session.add(course)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'course': {
            'id': course.id,
            'name': course.name,
            'teacher': course.teacher or '',
            'classroom': course.classroom or '',
            'day_of_week': course.day_of_week,
            'start_period': course.start_period,
            'end_period': course.end_period,
            'color': course.color,
            'remark': course.remark or ''
        }
    })


@app.route('/api/courses/<int:course_id>', methods=['PUT'])
def api_update_course(course_id):
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    data = request.get_json()
    name = data.get('name', '').strip()
    teacher = data.get('teacher', '').strip()
    classroom = data.get('classroom', '').strip()
    day_of_week = data.get('day_of_week', 0)
    start_period = data.get('start_period', 0)
    end_period = data.get('end_period', 0)
    color = data.get('color', '#667eea')
    remark = data.get('remark', '').strip()
    
    if not name:
        return jsonify({'error': '课程名称不能为空'}), 400
    
    if day_of_week < 1 or day_of_week > 7:
        return jsonify({'error': '星期选择无效'}), 400
    
    if start_period < 1 or end_period < start_period:
        return jsonify({'error': '节次设置无效'}), 400
    
    user_id = session['user_id']
    course = Course.query.filter_by(id=course_id, user_id=user_id).first()
    
    if not course:
        return jsonify({'error': '课程不存在'}), 404
    
    conflicting_course = Course.query.filter(
        Course.user_id == user_id,
        Course.id != course_id,
        Course.day_of_week == day_of_week,
        Course.start_period < end_period,
        Course.end_period > start_period
    ).first()
    
    if conflicting_course:
        return jsonify({
            'error': f'课程冲突！{conflicting_course.name} 已安排在第 {conflicting_course.start_period}-{conflicting_course.end_period} 节'
        }), 409
    
    course.name = name
    course.teacher = teacher
    course.classroom = classroom
    course.day_of_week = day_of_week
    course.start_period = start_period
    course.end_period = end_period
    course.color = color
    course.remark = remark
    db.session.commit()
    
    return jsonify({
        'success': True,
        'course': {
            'id': course.id,
            'name': course.name,
            'teacher': course.teacher or '',
            'classroom': course.classroom or '',
            'day_of_week': course.day_of_week,
            'start_period': course.start_period,
            'end_period': course.end_period,
            'color': course.color,
            'remark': course.remark or ''
        }
    })


@app.route('/api/courses/<int:course_id>', methods=['DELETE'])
def api_delete_course(course_id):
    if 'user_id' not in session:
        return jsonify({'error': '未登录'}), 401
    
    user_id = session['user_id']
    course = Course.query.filter_by(id=course_id, user_id=user_id).first()
    
    if not course:
        return jsonify({'error': '课程不存在'}), 404
    
    db.session.delete(course)
    db.session.commit()
    
    return jsonify({'success': True})


if __name__ == '__main__':
    import os

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
