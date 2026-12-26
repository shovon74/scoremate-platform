import os
from flask import Flask, has_request_context, redirect, render_template, request, url_for
from werkzeug.exceptions import MethodNotAllowed, NotFound
from flask_login import LoginManager, login_required, current_user
from config import Config
from models import db
from flask_cors import CORS
from blueprints.writing.task2 import writing_task2_bp
from blueprints.writing.task1 import writing_task1_bp
from blueprints.speaking.speaking import speaking_bp
from blueprints.auth.auth import auth_bp


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    CORS(app)

    # Cache busting: url_for('static', ...) adds ?v=<file's last change time>,
    # so browsers fetch a CSS or JS file again whenever it changes.
    @app.url_defaults
    def static_version(endpoint, values):
        if endpoint != 'static' or 'v' in values or not values.get('filename'):
            return
        try:
            values['v'] = int(os.stat(os.path.join(app.static_folder, values['filename'])).st_mtime)
        except OSError:
            pass  # a missing file gets a plain URL

    # SEO: one address per page. "/reading/" redirects (301) to "/reading"
    # when only the address without the slash exists.
    @app.before_request
    def _drop_trailing_slash():
        path = request.path
        if request.method != 'GET' or path == '/' or not path.endswith('/'):
            return None
        adapter = app.url_map.bind('')
        try:
            adapter.match(path)
            return None  # a route with the slash exists (e.g. /admin/listening/)
        except (NotFound, MethodNotAllowed):
            pass
        except Exception:
            return None  # e.g. Flask's own redirect to add a slash
        target = path.rstrip('/')
        try:
            adapter.match(target)
        except Exception:
            return None
        query = request.query_string.decode()
        return redirect(target + ('?' + query if query else ''), code=301)

    # The page's own address, for <link rel="canonical"> and Open Graph (templates/base.html)
    @app.context_processor
    def _canonical_url():
        if not has_request_context():
            return {}
        root = app.config.get('SITE_URL') or request.url_root.rstrip('/')
        return {'canonical_url': root + request.path}

    # Pages search engines must not list: test pages (Cambridge test content),
    # the student's own pages, sign-in, admin and the API. A header, so it
    # covers every response, JSON and redirects included. See /robots.txt.
    NOINDEX_PREFIXES = ('/test/', '/dashboard', '/auth/', '/admin', '/api/')

    @app.after_request
    def _noindex(response):
        if has_request_context() and request.path.startswith(NOINDEX_PREFIXES):
            response.headers['X-Robots-Tag'] = 'noindex'
        return response

    # Initialize database
    db.init_app(app)

    # Initialize Flask-Login
    login_manager = LoginManager()
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Please sign in to access ScoreMate.'
    login_manager.login_message_category = 'info'

    @login_manager.user_loader
    def load_user(user_id):
        from models.user import User
        return User.query.get(int(user_id))

    # Create tables (for development)
    with app.app_context():
        from models.user import User, EvaluationResult  # ensure models are registered
        from models.reading import ReadingTest, ReadingAttempt
        from models.listening import ListeningTest, ListeningAttempt
        from models.writing import WritingTest
        from models.speaking import SpeakingTest
        db.create_all()
        from utils.db_migrate import ensure_columns, fix_listening_titles
        ensure_columns(db)
        fix_listening_titles(db)
        from utils.test_meta import refresh_all
        refresh_all(db)  # provider, book, test number and question types on every test

    # Register Blueprints
    app.register_blueprint(writing_task2_bp, url_prefix='/api/writing/task2')
    app.register_blueprint(writing_task1_bp, url_prefix='/api/writing/task1')
    app.register_blueprint(speaking_bp, url_prefix='/api/speaking')
    from blueprints.admin.admin import admin_bp
    from blueprints.reading.reading_api import reading_api_bp
    from blueprints.reading.reading_admin import reading_admin_bp
    from blueprints.listening.listening_api import listening_api_bp
    from blueprints.listening.listening_admin import listening_admin_bp
    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(admin_bp, url_prefix='/admin')
    app.register_blueprint(reading_api_bp, url_prefix='/api/reading')
    app.register_blueprint(reading_admin_bp, url_prefix='/admin/reading')
    app.register_blueprint(listening_api_bp, url_prefix='/api/listening')
    app.register_blueprint(listening_admin_bp, url_prefix='/admin/listening')
    from blueprints.writing.writing_api import writing_api_bp
    from blueprints.writing.writing_admin import writing_admin_bp
    app.register_blueprint(writing_api_bp, url_prefix='/api/writing')
    app.register_blueprint(writing_admin_bp, url_prefix='/admin/writing')
    from blueprints.speaking.speaking_admin import speaking_admin_bp
    app.register_blueprint(speaking_admin_bp, url_prefix='/admin/speaking')
    from blueprints.pages.tests import test_pages_bp
    app.register_blueprint(test_pages_bp)
    from blueprints.pages.site import site_pages_bp
    app.register_blueprint(site_pages_bp)

    @app.route('/')
    def index():
        from blueprints.pages.site import render_page
        return render_page('pages/landing.html', 'home')

    @app.errorhandler(403)
    def forbidden(e):
        return render_template('errors/403.html'), 403

    @app.route('/test-admin')
    @login_required
    def test_admin():
        from utils.decorators import role_required
        from models.user import User

        @role_required(User.ROLE_SUPER_ADMIN)
        def protected_view():
            return "Welcome, Super Admin!"
            
        return protected_view()

    @app.route('/dashboard')
    @login_required
    def dashboard():
        from models.user import EvaluationResult
        from models.reading import ReadingAttempt
        from models.listening import ListeningAttempt

        HISTORY_LIMIT = 10

        def _iso(dt):
            # Stored times are naive UTC; mark them so the browser reads them right.
            return dt.isoformat() + 'Z' if dt else None

        def _date(dt):
            return dt.strftime('%b %d, %Y') if dt else ''

        # Writing and Speaking: summary plus recent history per module
        modules = [
            ('task1_academic', 'Writing Task 1 (Academic)'),
            ('task1_general', 'Writing Task 1 (General)'),
            ('task2', 'Writing Task 2'),
            ('speaking_part1', 'Speaking Part 1'),
            ('speaking_part2', 'Speaking Part 2'),
            ('speaking_part3', 'Speaking Part 3'),
        ]
        from models.writing import WritingTest
        from models.speaking import SpeakingTest
        from blueprints.pages.tests import short_test_name
        bank = {}  # Writing and Speaking bank tests named in the results below, by (module type, slug)

        def _bank_test(model, slug):
            if slug and (model, slug) not in bank:
                bank[(model, slug)] = model.query.filter_by(slug=slug).first()
            return bank.get((model, slug))

        def _bank_entry(r):
            # A task or part from a test bank names its test and links back to it
            if r.module.startswith('speaking_part'):
                test = _bank_test(SpeakingTest, r.test_slug)
                if not test:
                    return {}
                part = int(r.module[-1])
                return {
                    'test_title': f"{short_test_name(test.title, test.source_book, None)} · Part {part}",
                    'test_url': url_for('test_pages.speaking_bank', slug=test.slug, part=part) if test.is_published else None,
                }
            test = _bank_test(WritingTest, r.test_slug)
            if not test:
                return {}
            task = 2 if r.module == 'task2' else 1
            name = short_test_name(test.title, test.source_book, test.category)
            return {
                'test_title': f'{name} · Task {task}',
                'test_url': url_for('test_pages.writing_bank', slug=test.slug, task=task) if test.is_published else None,
            }

        stats = []
        for module_id, module_name in modules:
            query = EvaluationResult.query.filter_by(
                user_id=current_user.id, module=module_id
            )
            results = (query.order_by(EvaluationResult.created_at.desc())
                       .limit(HISTORY_LIMIT).all())
            stats.append({
                'id': module_id,
                'name': module_name,
                'attempts': query.count(),
                'last_score': results[0].band_score if results else None,
                'history': [{
                    'band_score':    r.band_score,
                    'completed_at':  _date(r.created_at),
                    'completed_iso': _iso(r.created_at),
                    **_bank_entry(r),
                } for r in results],
            })

        # Reading and Listening: recent attempts plus true totals
        reading_query = ReadingAttempt.query.filter_by(user_id=current_user.id)
        raw_attempts = (reading_query
                        .order_by(ReadingAttempt.completed_at.desc())
                        .limit(HISTORY_LIMIT).all())
        reading_data = [{
            'test_title':    a.test.title if a.test else 'Deleted Test',
            'test_slug':     a.test.slug  if a.test else None,
            'score':         a.score,
            'total':         a.test.total_questions if a.test else 0,
            'band_score':    a.band_score,
            'time_taken':    a.time_taken,
            'completed_at':  _date(a.completed_at),
            'completed_iso': _iso(a.completed_at),
        } for a in raw_attempts]

        listening_query = ListeningAttempt.query.filter_by(user_id=current_user.id)
        raw_listening = (listening_query
                         .order_by(ListeningAttempt.completed_at.desc())
                         .limit(HISTORY_LIMIT).all())

        def _fmt_time(secs):
            if not secs:
                return None
            return f"{secs // 60}:{secs % 60:02d}"

        listening_data = [{
            'test_title':    a.test.title if a.test else 'Deleted Test',
            'test_slug':     a.test.slug  if a.test else None,
            'score':         a.score,
            'total':         a.test.total_questions if a.test else 0,
            'band_score':    a.band_score,
            'time_str':      _fmt_time(a.time_taken),
            'completed_at':  _date(a.completed_at),
            'completed_iso': _iso(a.completed_at),
        } for a in raw_listening]

        counts = {
            'reading':   reading_query.count(),
            'listening': listening_query.count(),
        }

        return render_template(
            'dashboard.html',
            stats=stats,
            reading_data=reading_data,
            listening_data=listening_data,
            counts=counts,
            active_page='dashboard',
        )

    return app


app = create_app()

if __name__ == '__main__':
    app.run(debug=Config.DEBUG)