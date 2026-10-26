from flask import Flask
from config import Config


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    from app.routes.main import bp as main_bp
    from app.routes.gmail import bp as gmail_bp
    app.register_blueprint(main_bp)
    app.register_blueprint(gmail_bp)

    return app
