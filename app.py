"""
Clinical Workflow Orchestration Tool - Main Flask Application
"""
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from flask_jwt_extended import get_jwt_identity
from config import config
from models import db, User, Site, Workflow, Task
from security import init_auth, login_user, register_user, require_auth, require_role, get_current_user, log_action
from engine import WorkflowEngine, TaskRouter
from services import NotificationService, AutomationService
from analytics import BottleneckDetector, MetricsCalculator
from datetime import datetime
import logging
import os

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Create Flask app
app = Flask(__name__, static_folder='static')

# Load configuration
env = os.environ.get('FLASK_ENV', 'development')
app.config.from_object(config[env])

# Initialize extensions
db.init_app(app)
CORS(app)
init_auth(app)

# Initialize services
notification_service = NotificationService(app)
automation_service = AutomationService(app, notification_service)

# Initialize engines
workflow_engine = WorkflowEngine()
task_router = TaskRouter()
bottleneck_detector = BottleneckDetector()
metrics_calculator = MetricsCalculator()


# ============================================================================
# AUTHENTICATION ROUTES
# ============================================================================

@app.route('/api/auth/register', methods=['POST'])
def api_register():
    """Register a new user"""
    try:
        data = request.get_json()
        user = register_user(data)
        return jsonify({
            'message': 'User registered successfully',
            'user': user.to_dict()
        }), 201
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        logger.error(f"Registration error: {str(e)}")
        return jsonify({'error': 'Registration failed'}), 500


@app.route('/api/auth/login', methods=['POST'])
def api_login():
    """Login user"""
    try:
        data = request.get_json()
        result = login_user(
            data.get('username'),
            data.get('password'),
            request.remote_addr
        )
        
        if not result:
            return jsonify({'error': 'Invalid credentials'}), 401
        
        return jsonify(result), 200
    except Exception as e:
        logger.error(f"Login error: {str(e)}")
        return jsonify({'error': 'Login failed'}), 500


@app.route('/api/auth/me', methods=['GET'])
@require_auth
def api_get_current_user():
    """Get current user info"""
    user = get_current_user()
    return jsonify(user.to_dict()), 200


# ============================================================================
# SITE ROUTES
# ============================================================================

@app.route('/api/sites', methods=['GET'])
@require_auth
def api_get_sites():
    """Get all sites"""
    sites = Site.query.all()
    return jsonify([site.to_dict() for site in sites]), 200


@app.route('/api/sites/<int:site_id>', methods=['GET'])
@require_auth
def api_get_site(site_id):
    """Get site by ID"""
    site = Site.query.get_or_404(site_id)
    return jsonify(site.to_dict()), 200


@app.route('/api/sites', methods=['POST'])
@require_role('admin', 'manager')
def api_create_site():
    """Create a new site"""
    try:
        data = request.get_json()
        site = Site(
            site_code=data['site_code'],
            name=data['name'],
            address=data.get('address'),
            city=data.get('city'),
            state=data.get('state'),
            country=data.get('country'),
            postal_code=data.get('postal_code'),
            phone=data.get('phone'),
            email=data.get('email'),
            site_type=data.get('site_type'),
            capacity=data.get('capacity')
        )
        
        db.session.add(site)
        db.session.commit()
        
        log_action('create_site', 'site', site.id, f'Created site {site.name}')
        
        return jsonify(site.to_dict()), 201
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error creating site: {str(e)}")
        return jsonify({'error': 'Failed to create site'}), 500


# ============================================================================
# WORKFLOW ROUTES
# ============================================================================

@app.route('/api/workflows', methods=['GET'])
@require_auth
def api_get_workflows():
    """Get all workflows with optional filters"""
    site_id = request.args.get('site_id', type=int)
    status = request.args.get('status')
    
    query = Workflow.query
    
    if site_id:
        query = query.filter_by(site_id=site_id)
    if status:
        query = query.filter_by(status=status)
    
    workflows = query.order_by(Workflow.created_at.desc()).all()
    return jsonify([w.to_dict() for w in workflows]), 200


@app.route('/api/workflows/<int:workflow_id>', methods=['GET'])
@require_auth
def api_get_workflow(workflow_id):
    """Get workflow by ID"""
    workflow = Workflow.query.get_or_404(workflow_id)
    return jsonify(workflow.to_dict(include_tasks=True)), 200


@app.route('/api/workflows', methods=['POST'])
@require_role('admin', 'manager')
def api_create_workflow():
    """Create a new workflow"""
    try:
        data = request.get_json()
        workflow = workflow_engine.create_workflow(
            workflow_data=data.get('workflow'),
            tasks_data=data.get('tasks')
        )
        
        log_action('create_workflow', 'workflow', workflow.id, f'Created workflow {workflow.name}')
        
        return jsonify(workflow.to_dict(include_tasks=True)), 201
    except Exception as e:
        logger.error(f"Error creating workflow: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/workflows/<int:workflow_id>/start', methods=['POST'])
@require_role('admin', 'manager')
def api_start_workflow(workflow_id):
    """Start a workflow"""
    try:
        workflow = workflow_engine.start_workflow(workflow_id)
        log_action('start_workflow', 'workflow', workflow_id, f'Started workflow {workflow.name}')
        return jsonify(workflow.to_dict()), 200
    except Exception as e:
        logger.error(f"Error starting workflow: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/workflows/<int:workflow_id>/status', methods=['GET'])
@require_auth
def api_get_workflow_status(workflow_id):
    """Get detailed workflow status"""
    try:
        status = workflow_engine.get_workflow_status(workflow_id)
        return jsonify(status), 200
    except Exception as e:
        logger.error(f"Error getting workflow status: {str(e)}")
        return jsonify({'error': str(e)}), 500


# ============================================================================
# TASK ROUTES
# ============================================================================

@app.route('/api/tasks', methods=['GET'])
@require_auth
def api_get_tasks():
    """Get tasks with optional filters"""
    workflow_id = request.args.get('workflow_id', type=int)
    site_id = request.args.get('site_id', type=int)
    assignee_id = request.args.get('assignee_id', type=int)
    status = request.args.get('status')
    
    query = Task.query
    
    if workflow_id:
        query = query.filter_by(workflow_id=workflow_id)
    if site_id:
        query = query.filter_by(site_id=site_id)
    if assignee_id:
        query = query.filter_by(assignee_id=assignee_id)
    if status:
        query = query.filter_by(status=status)
    
    tasks = query.order_by(Task.created_at.desc()).all()
    return jsonify([t.to_dict() for t in tasks]), 200


@app.route('/api/tasks/<int:task_id>', methods=['GET'])
@require_auth
def api_get_task(task_id):
    """Get task by ID"""
    task = Task.query.get_or_404(task_id)
    return jsonify(task.to_dict()), 200


@app.route('/api/tasks/<int:task_id>/assign', methods=['POST'])
@require_role('admin', 'manager')
def api_assign_task(task_id):
    """Assign task to a user"""
    try:
        data = request.get_json()
        user_id = data.get('user_id')
        
        task = Task.query.get_or_404(task_id)
        task.assign_to(user_id)
        
        # Send notification
        notification_service.notify_task_assigned(task, task.assignee)
        
        log_action('assign_task', 'task', task_id, f'Assigned task to user {user_id}')
        
        return jsonify(task.to_dict()), 200
    except Exception as e:
        logger.error(f"Error assigning task: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/tasks/<int:task_id>/auto-assign', methods=['POST'])
@require_role('admin', 'manager')
def api_auto_assign_task(task_id):
    """Auto-assign task using intelligent routing"""
    try:
        task = task_router.auto_assign_task(task_id)
        
        # Send notification
        if task.assignee:
            notification_service.notify_task_assigned(task, task.assignee)
        
        log_action('auto_assign_task', 'task', task_id, 'Auto-assigned task')
        
        return jsonify(task.to_dict()), 200
    except Exception as e:
        logger.error(f"Error auto-assigning task: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/tasks/<int:task_id>/start', methods=['POST'])
@require_auth
def api_start_task(task_id):
    """Start a task"""
    try:
        task = Task.query.get_or_404(task_id)
        
        # Verify user is assignee
        user = get_current_user()
        if task.assignee_id != user.id and user.role not in ['admin', 'manager']:
            return jsonify({'error': 'Not authorized'}), 403
        
        if task.start():
            log_action('start_task', 'task', task_id, 'Started task')
            return jsonify(task.to_dict()), 200
        else:
            return jsonify({'error': 'Task cannot be started (dependencies not met)'}), 400
    except Exception as e:
        logger.error(f"Error starting task: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/tasks/<int:task_id>/complete', methods=['POST'])
@require_auth
def api_complete_task(task_id):
    """Complete a task"""
    try:
        task = Task.query.get_or_404(task_id)
        
        # Verify user is assignee
        user = get_current_user()
        if task.assignee_id != user.id and user.role not in ['admin', 'manager']:
            return jsonify({'error': 'Not authorized'}), 403
        
        task.complete()
        log_action('complete_task', 'task', task_id, 'Completed task')
        
        return jsonify(task.to_dict()), 200
    except Exception as e:
        logger.error(f"Error completing task: {str(e)}")
        return jsonify({'error': str(e)}), 500


# ============================================================================
# ANALYTICS ROUTES
# ============================================================================

@app.route('/api/analytics/dashboard', methods=['GET'])
@require_auth
def api_get_dashboard():
    """Get dashboard summary"""
    site_id = request.args.get('site_id', type=int)
    summary = metrics_calculator.get_dashboard_summary(site_id)
    return jsonify(summary), 200


@app.route('/api/analytics/bottlenecks', methods=['GET'])
@require_auth
def api_get_bottlenecks():
    """Get bottlenecks"""
    workflow_id = request.args.get('workflow_id', type=int)
    site_id = request.args.get('site_id', type=int)
    
    if workflow_id:
        bottlenecks = bottleneck_detector.detect_workflow_bottlenecks(workflow_id)
    elif site_id:
        bottlenecks = bottleneck_detector.detect_site_bottlenecks(site_id)
    else:
        return jsonify({'error': 'workflow_id or site_id required'}), 400
    
    return jsonify(bottlenecks), 200


@app.route('/api/analytics/metrics/workflow/<int:workflow_id>', methods=['GET'])
@require_auth
def api_get_workflow_metrics(workflow_id):
    """Get workflow metrics"""
    try:
        metrics = metrics_calculator.calculate_workflow_metrics(workflow_id)
        return jsonify(metrics), 200
    except Exception as e:
        logger.error(f"Error calculating metrics: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/analytics/metrics/site/<int:site_id>', methods=['GET'])
@require_auth
def api_get_site_metrics(site_id):
    """Get site metrics"""
    try:
        days = request.args.get('days', default=30, type=int)
        metrics = metrics_calculator.calculate_site_metrics(site_id, days)
        return jsonify(metrics), 200
    except Exception as e:
        logger.error(f"Error calculating metrics: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/analytics/automation-impact', methods=['GET'])
@require_auth
def api_get_automation_impact():
    """Get automation impact metrics"""
    site_id = request.args.get('site_id', type=int)
    days = request.args.get('days', default=30, type=int)
    
    impact = metrics_calculator.calculate_automation_impact(site_id, days)
    return jsonify(impact), 200


# ============================================================================
# WORKLOAD MANAGEMENT ROUTES
# ============================================================================

@app.route('/api/workload/user/<int:user_id>', methods=['GET'])
@require_auth
def api_get_user_workload(user_id):
    """Get user workload"""
    try:
        workload = task_router.get_user_workload(user_id)
        return jsonify(workload), 200
    except Exception as e:
        logger.error(f"Error getting workload: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/workload/site/<int:site_id>', methods=['GET'])
@require_auth
def api_get_site_workload(site_id):
    """Get site workload distribution"""
    try:
        workload = task_router.get_site_workload(site_id)
        return jsonify(workload), 200
    except Exception as e:
        logger.error(f"Error getting workload: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/workload/balance', methods=['POST'])
@require_role('admin', 'manager')
def api_balance_workload():
    """Balance workload across users"""
    try:
        site_id = request.get_json().get('site_id')
        count = task_router.balance_workload(site_id)
        
        log_action('balance_workload', 'site', site_id, f'Balanced workload, reassigned {count} tasks')
        
        return jsonify({'reassigned_count': count}), 200
    except Exception as e:
        logger.error(f"Error balancing workload: {str(e)}")
        return jsonify({'error': str(e)}), 500


# ============================================================================
# STATIC FILES
# ============================================================================

@app.route('/')
def index():
    """Serve main page"""
    return send_from_directory('static', 'index.html')


@app.route('/<path:path>')
def serve_static(path):
    """Serve static files"""
    return send_from_directory('static', path)


# ============================================================================
# DATABASE INITIALIZATION
# ============================================================================

@app.cli.command()
def init_db():
    """Initialize the database"""
    db.create_all()
    print("Database initialized!")


@app.cli.command()
def seed_db():
    """Seed database with sample data"""
    from database.seed_data import seed_database
    seed_database()
    print("Database seeded!")


# ============================================================================
# ERROR HANDLERS
# ============================================================================

@app.errorhandler(404)
def not_found(error):
    return jsonify({'error': 'Not found'}), 404


@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return jsonify({'error': 'Internal server error'}), 500


# ============================================================================
# APPLICATION ENTRY POINT
# ============================================================================

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    
    app.run(debug=True, host='0.0.0.0', port=5000)
