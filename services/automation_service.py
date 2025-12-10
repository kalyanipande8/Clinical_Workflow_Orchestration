"""
Automation service for workflow triggers and scheduled tasks
"""
from apscheduler.schedulers.background import BackgroundScheduler
from datetime import datetime, timedelta
from models import db, Task, Workflow, User
from services.notification_service import NotificationService
from engine.task_router import TaskRouter
import logging

logger = logging.getLogger(__name__)


class AutomationService:
    """Service for workflow automation and scheduled tasks"""
    
    def __init__(self, app=None, notification_service=None):
        self.app = app
        self.notification_service = notification_service
        self.scheduler = BackgroundScheduler()
        self.task_router = TaskRouter()
        
        if app:
            self.init_app(app)
    
    def init_app(self, app):
        """Initialize automation service with Flask app"""
        self.app = app
        
        # Schedule automated tasks
        self.schedule_tasks()
        
        # Start scheduler
        if not self.scheduler.running:
            self.scheduler.start()
            logger.info("Automation scheduler started")
    
    def schedule_tasks(self):
        """Schedule automated tasks"""
        # Check for overdue tasks every hour
        self.scheduler.add_job(
            func=self.check_overdue_tasks,
            trigger='interval',
            hours=1,
            id='check_overdue_tasks',
            replace_existing=True
        )
        
        # Check for tasks due soon every 4 hours
        self.scheduler.add_job(
            func=self.check_tasks_due_soon,
            trigger='interval',
            hours=4,
            id='check_tasks_due_soon',
            replace_existing=True
        )
        
        # Auto-assign unassigned tasks every 30 minutes
        self.scheduler.add_job(
            func=self.auto_assign_pending_tasks,
            trigger='interval',
            minutes=30,
            id='auto_assign_tasks',
            replace_existing=True
        )
        
        # Balance workload daily
        self.scheduler.add_job(
            func=self.daily_workload_balance,
            trigger='cron',
            hour=8,
            minute=0,
            id='daily_workload_balance',
            replace_existing=True
        )
        
        # Send daily summaries
        self.scheduler.add_job(
            func=self.send_daily_summaries,
            trigger='cron',
            hour=7,
            minute=0,
            id='daily_summaries',
            replace_existing=True
        )
        
        # Check for bottlenecks every 6 hours
        self.scheduler.add_job(
            func=self.check_bottlenecks,
            trigger='interval',
            hours=6,
            id='check_bottlenecks',
            replace_existing=True
        )
    
    def check_overdue_tasks(self):
        """Check for overdue tasks and send notifications"""
        with self.app.app_context():
            try:
                now = datetime.utcnow()
                overdue_tasks = Task.query.filter(
                    Task.due_date < now,
                    Task.status.in_(['assigned', 'in_progress'])
                ).all()
                
                logger.info(f"Found {len(overdue_tasks)} overdue tasks")
                
                for task in overdue_tasks:
                    if task.assignee:
                        self.notification_service.notify_task_overdue(task, task.assignee)
                
            except Exception as e:
                logger.error(f"Error checking overdue tasks: {str(e)}")
    
    def check_tasks_due_soon(self):
        """Check for tasks due soon and send reminders"""
        with self.app.app_context():
            try:
                now = datetime.utcnow()
                soon = now + timedelta(hours=24)
                
                tasks_due_soon = Task.query.filter(
                    Task.due_date.between(now, soon),
                    Task.status.in_(['assigned', 'in_progress'])
                ).all()
                
                logger.info(f"Found {len(tasks_due_soon)} tasks due soon")
                
                for task in tasks_due_soon:
                    if task.assignee and task.due_date:
                        hours_remaining = (task.due_date - now).total_seconds() / 3600
                        self.notification_service.notify_task_due_soon(
                            task, 
                            task.assignee, 
                            hours_remaining
                        )
                
            except Exception as e:
                logger.error(f"Error checking tasks due soon: {str(e)}")
    
    def auto_assign_pending_tasks(self):
        """Automatically assign pending tasks"""
        with self.app.app_context():
            try:
                # Get unassigned tasks
                pending_tasks = Task.query.filter_by(
                    assignee_id=None,
                    status='pending'
                ).filter(
                    Task.workflow.has(status='in_progress')
                ).all()
                
                logger.info(f"Found {len(pending_tasks)} pending tasks for auto-assignment")
                
                assigned_count = 0
                for task in pending_tasks:
                    # Check if task can start (dependencies met)
                    if task.can_start():
                        try:
                            self.task_router.auto_assign_task(task.id)
                            assigned_count += 1
                            
                            # Send notification
                            if task.assignee:
                                self.notification_service.notify_task_assigned(task, task.assignee)
                        except Exception as e:
                            logger.error(f"Error auto-assigning task {task.id}: {str(e)}")
                
                logger.info(f"Auto-assigned {assigned_count} tasks")
                
            except Exception as e:
                logger.error(f"Error in auto-assignment: {str(e)}")
    
    def daily_workload_balance(self):
        """Balance workload across all sites daily"""
        with self.app.app_context():
            try:
                from models import Site
                
                sites = Site.query.filter_by(status='active').all()
                total_reassigned = 0
                
                for site in sites:
                    reassigned = self.task_router.balance_workload(site.id)
                    total_reassigned += reassigned
                
                logger.info(f"Daily workload balance: reassigned {total_reassigned} tasks across {len(sites)} sites")
                
            except Exception as e:
                logger.error(f"Error in daily workload balance: {str(e)}")
    
    def send_daily_summaries(self):
        """Send daily summary emails to all active users"""
        with self.app.app_context():
            try:
                users = User.query.filter_by(is_active=True).all()
                
                for user in users:
                    summary_data = self._generate_user_summary(user)
                    self.notification_service.send_daily_summary(user, summary_data)
                
                logger.info(f"Sent daily summaries to {len(users)} users")
                
            except Exception as e:
                logger.error(f"Error sending daily summaries: {str(e)}")
    
    def check_bottlenecks(self):
        """Check for workflow bottlenecks and notify managers"""
        with self.app.app_context():
            try:
                from engine.workflow_engine import WorkflowEngine
                
                engine = WorkflowEngine()
                active_workflows = Workflow.query.filter_by(status='in_progress').all()
                
                for workflow in active_workflows:
                    bottlenecks = engine.get_bottlenecks(workflow.id)
                    
                    if bottlenecks:
                        # Notify managers at the site
                        managers = User.query.filter_by(
                            site_id=workflow.site_id,
                            role='manager',
                            is_active=True
                        ).all()
                        
                        for bottleneck in bottlenecks:
                            if bottleneck['severity'] == 'high':
                                for manager in managers:
                                    self.notification_service.notify_bottleneck_detected(
                                        workflow,
                                        bottleneck,
                                        [manager]
                                    )
                
                logger.info(f"Checked {len(active_workflows)} workflows for bottlenecks")
                
            except Exception as e:
                logger.error(f"Error checking bottlenecks: {str(e)}")
    
    def _generate_user_summary(self, user):
        """Generate daily summary data for a user"""
        now = datetime.utcnow()
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        
        # Get user's tasks
        all_tasks = Task.query.filter_by(assignee_id=user.id).all()
        
        completed_today = Task.query.filter_by(
            assignee_id=user.id,
            status='completed'
        ).filter(Task.completed_at >= today_start).count()
        
        in_progress = Task.query.filter_by(
            assignee_id=user.id,
            status='in_progress'
        ).count()
        
        overdue = sum(1 for t in all_tasks if t.is_overdue)
        
        # Get upcoming deadlines
        upcoming = Task.query.filter_by(
            assignee_id=user.id
        ).filter(
            Task.status.in_(['assigned', 'in_progress']),
            Task.due_date.isnot(None),
            Task.due_date > now
        ).order_by(Task.due_date).limit(5).all()
        
        upcoming_deadlines = [
            {
                'title': t.title,
                'due_date': t.due_date.strftime('%Y-%m-%d %H:%M')
            }
            for t in upcoming
        ]
        
        return {
            'total_tasks': len(all_tasks),
            'completed_today': completed_today,
            'in_progress': in_progress,
            'overdue': overdue,
            'upcoming_deadlines': upcoming_deadlines
        }
    
    def shutdown(self):
        """Shutdown the scheduler"""
        if self.scheduler.running:
            self.scheduler.shutdown()
            logger.info("Automation scheduler stopped")
