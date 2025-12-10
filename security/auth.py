"""
Authentication and authorization module
"""
from functools import wraps
from flask import request, jsonify
from flask_jwt_extended import JWTManager, create_access_token, create_refresh_token, get_jwt_identity, verify_jwt_in_request
from models import User, AuditLog, db
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

jwt = JWTManager()


def init_auth(app):
    """Initialize authentication with Flask app"""
    jwt.init_app(app)


def login_user(username, password, ip_address=None):
    """
    Authenticate user and return tokens
    
    Returns:
        dict with access_token, refresh_token, and user info
    """
    user = User.query.filter_by(username=username).first()
    
    if not user or not user.check_password(password):
        logger.warning(f"Failed login attempt for username: {username}")
        return None
    
    if not user.is_active:
        logger.warning(f"Login attempt for inactive user: {username}")
        return None
    
    # Update last login
    user.last_login = datetime.utcnow()
    
    # Create audit log
    audit = AuditLog(
        user_id=user.id,
        action='login',
        resource_type='user',
        resource_id=user.id,
        details='User logged in',
        ip_address=ip_address
    )
    db.session.add(audit)
    db.session.commit()
    
    # Create tokens
    access_token = create_access_token(identity=user.id)
    refresh_token = create_refresh_token(identity=user.id)
    
    logger.info(f"User {username} logged in successfully")
    
    return {
        'access_token': access_token,
        'refresh_token': refresh_token,
        'user': user.to_dict()
    }


def register_user(user_data):
    """Register a new user"""
    # Check if username or email already exists
    if User.query.filter_by(username=user_data['username']).first():
        raise ValueError("Username already exists")
    
    if User.query.filter_by(email=user_data['email']).first():
        raise ValueError("Email already exists")
    
    # Create user
    user = User(
        username=user_data['username'],
        email=user_data['email'],
        first_name=user_data.get('first_name'),
        last_name=user_data.get('last_name'),
        phone=user_data.get('phone'),
        role=user_data.get('role', 'user'),
        site_id=user_data.get('site_id')
    )
    
    user.set_password(user_data['password'])
    
    db.session.add(user)
    db.session.commit()
    
    logger.info(f"New user registered: {user.username}")
    
    return user


def require_auth(f):
    """Decorator to require authentication"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        verify_jwt_in_request()
        return f(*args, **kwargs)
    return decorated_function


def require_role(*roles):
    """Decorator to require specific role(s)"""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            verify_jwt_in_request()
            user_id = get_jwt_identity()
            user = User.query.get(user_id)
            
            if not user or user.role not in roles:
                return jsonify({'error': 'Insufficient permissions'}), 403
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def get_current_user():
    """Get currently authenticated user"""
    try:
        verify_jwt_in_request()
        user_id = get_jwt_identity()
        return User.query.get(user_id)
    except:
        return None


def log_action(action, resource_type=None, resource_id=None, details=None):
    """Log user action to audit trail"""
    user = get_current_user()
    if not user:
        return
    
    audit = AuditLog(
        user_id=user.id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details,
        ip_address=request.remote_addr if request else None
    )
    
    db.session.add(audit)
    db.session.commit()
