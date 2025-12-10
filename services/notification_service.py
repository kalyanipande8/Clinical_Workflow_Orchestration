"""
Automated notification service for email and SMS alerts
"""
from flask_mail import Mail, Message
from twilio.rest import Client
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class NotificationService:
    """Service for sending automated notifications"""
    
    def __init__(self, app=None):
        self.mail = None
        self.twilio_client = None
        self.app = app
        
        if app:
            self.init_app(app)
    
    def init_app(self, app):
        """Initialize notification service with Flask app"""
        self.app = app
        
        # Initialize Flask-Mail
        self.mail = Mail(app)
        
        # Initialize Twilio if credentials are provided
        if app.config.get('TWILIO_ACCOUNT_SID') and app.config.get('TWILIO_AUTH_TOKEN'):
            self.twilio_client = Client(
                app.config['TWILIO_ACCOUNT_SID'],
                app.config['TWILIO_AUTH_TOKEN']
            )
    
    def send_email(self, to, subject, body, html=None):
        """
        Send email notification
        
        Args:
            to: Recipient email address or list of addresses
            subject: Email subject
            body: Plain text body
            html: Optional HTML body
        
        Returns:
            True if sent successfully
        """
        try:
            if not self.app.config.get('ENABLE_EMAIL_NOTIFICATIONS', True):
                logger.info(f"Email notifications disabled. Would have sent: {subject} to {to}")
                return False
            
            msg = Message(
                subject=subject,
                recipients=[to] if isinstance(to, str) else to,
                body=body,
                html=html,
                sender=self.app.config.get('MAIL_DEFAULT_SENDER')
            )
            
            self.mail.send(msg)
            logger.info(f"Email sent to {to}: {subject}")
            return True
            
        except Exception as e:
            logger.error(f"Error sending email: {str(e)}")
            return False
    
    def send_sms(self, to, body):
        """
        Send SMS notification via Twilio
        
        Args:
            to: Recipient phone number
            body: SMS message body
        
        Returns:
            True if sent successfully
        """
        try:
            if not self.app.config.get('ENABLE_SMS_NOTIFICATIONS', False):
                logger.info(f"SMS notifications disabled. Would have sent to {to}: {body}")
                return False
            
            if not self.twilio_client:
                logger.warning("Twilio client not initialized")
                return False
            
            message = self.twilio_client.messages.create(
                body=body,
                from_=self.app.config['TWILIO_PHONE_NUMBER'],
                to=to
            )
            
            logger.info(f"SMS sent to {to}: {message.sid}")
            return True
            
        except Exception as e:
            logger.error(f"Error sending SMS: {str(e)}")
            return False
    
    def notify_task_assigned(self, task, user):
        """Send notification when task is assigned"""
        subject = f"New Task Assigned: {task.title}"
        
        body = f"""
Hello {user.full_name},

You have been assigned a new task:

Task: {task.title}
Priority: {task.priority}
Due Date: {task.due_date.strftime('%Y-%m-%d %H:%M') if task.due_date else 'Not set'}
Workflow: {task.workflow.name}
Site: {task.site.name}

Description:
{task.description or 'No description provided'}

Please log in to the Clinical Workflow Orchestration system to view details and start working on this task.

Best regards,
Clinical Workflow Orchestration System
"""
        
        html = f"""
<html>
<body style="font-family: Arial, sans-serif;">
    <h2>New Task Assigned</h2>
    <p>Hello {user.full_name},</p>
    <p>You have been assigned a new task:</p>
    
    <div style="background-color: #f5f5f5; padding: 15px; border-left: 4px solid #4CAF50;">
        <h3 style="margin-top: 0;">{task.title}</h3>
        <p><strong>Priority:</strong> <span style="color: {'#f44336' if task.priority == 'Critical' else '#ff9800' if task.priority == 'High' else '#2196F3'};">{task.priority}</span></p>
        <p><strong>Due Date:</strong> {task.due_date.strftime('%Y-%m-%d %H:%M') if task.due_date else 'Not set'}</p>
        <p><strong>Workflow:</strong> {task.workflow.name}</p>
        <p><strong>Site:</strong> {task.site.name}</p>
    </div>
    
    <p><strong>Description:</strong></p>
    <p>{task.description or 'No description provided'}</p>
    
    <p>Please log in to the Clinical Workflow Orchestration system to view details and start working on this task.</p>
    
    <p>Best regards,<br>Clinical Workflow Orchestration System</p>
</body>
</html>
"""
        
        # Send email
        if user.email:
            self.send_email(user.email, subject, body, html)
        
        # Send SMS for critical tasks
        if task.priority == 'Critical' and user.phone:
            sms_body = f"URGENT: New critical task assigned - {task.title}. Due: {task.due_date.strftime('%m/%d %H:%M') if task.due_date else 'ASAP'}"
            self.send_sms(user.phone, sms_body)
    
    def notify_task_due_soon(self, task, user, hours_remaining):
        """Send notification when task is due soon"""
        subject = f"Task Due Soon: {task.title}"
        
        body = f"""
Hello {user.full_name},

This is a reminder that your task is due in {hours_remaining:.1f} hours:

Task: {task.title}
Priority: {task.priority}
Due Date: {task.due_date.strftime('%Y-%m-%d %H:%M')}
Status: {task.status}

Please complete this task as soon as possible.

Best regards,
Clinical Workflow Orchestration System
"""
        
        if user.email:
            self.send_email(user.email, subject, body)
    
    def notify_task_overdue(self, task, user):
        """Send notification when task is overdue"""
        subject = f"OVERDUE: {task.title}"
        
        body = f"""
Hello {user.full_name},

ALERT: Your task is now overdue:

Task: {task.title}
Priority: {task.priority}
Was Due: {task.due_date.strftime('%Y-%m-%d %H:%M')}
Status: {task.status}

Please complete this task immediately or contact your manager.

Best regards,
Clinical Workflow Orchestration System
"""
        
        if user.email:
            self.send_email(user.email, subject, body)
        
        # Send SMS for overdue tasks
        if user.phone:
            sms_body = f"OVERDUE: Task '{task.title}' was due {task.due_date.strftime('%m/%d')}. Please complete ASAP."
            self.send_sms(user.phone, sms_body)
    
    def notify_workflow_completed(self, workflow, site_users):
        """Send notification when workflow is completed"""
        subject = f"Workflow Completed: {workflow.name}"
        
        for user in site_users:
            body = f"""
Hello {user.full_name},

Great news! A workflow at your site has been completed:

Workflow: {workflow.name}
Site: {workflow.site.name}
Completion Date: {workflow.completed_at.strftime('%Y-%m-%d %H:%M')}
Duration: {workflow.actual_duration_hours:.1f} hours
Total Tasks: {len(workflow.tasks)}

Congratulations to everyone involved!

Best regards,
Clinical Workflow Orchestration System
"""
            
            if user.email:
                self.send_email(user.email, subject, body)
    
    def notify_bottleneck_detected(self, workflow, bottleneck_info, managers):
        """Send notification when bottleneck is detected"""
        subject = f"Bottleneck Detected: {workflow.name}"
        
        for manager in managers:
            body = f"""
Hello {manager.full_name},

A bottleneck has been detected in workflow: {workflow.name}

Issue: {bottleneck_info.get('issue')}
Severity: {bottleneck_info.get('severity')}
Task: {bottleneck_info.get('task', {}).get('title')}

Please review and take action to resolve this bottleneck.

Best regards,
Clinical Workflow Orchestration System
"""
            
            if manager.email:
                self.send_email(manager.email, subject, body)
    
    def send_daily_summary(self, user, summary_data):
        """Send daily summary email to user"""
        subject = "Daily Workflow Summary"
        
        body = f"""
Hello {user.full_name},

Here's your daily workflow summary:

Tasks Assigned to You:
- Total: {summary_data.get('total_tasks', 0)}
- Completed Today: {summary_data.get('completed_today', 0)}
- In Progress: {summary_data.get('in_progress', 0)}
- Overdue: {summary_data.get('overdue', 0)}

Upcoming Deadlines:
{self._format_upcoming_deadlines(summary_data.get('upcoming_deadlines', []))}

Have a productive day!

Best regards,
Clinical Workflow Orchestration System
"""
        
        if user.email:
            self.send_email(user.email, subject, body)
    
    def _format_upcoming_deadlines(self, deadlines):
        """Format upcoming deadlines for email"""
        if not deadlines:
            return "- No upcoming deadlines"
        
        lines = []
        for task in deadlines[:5]:  # Show top 5
            lines.append(f"- {task['title']} (Due: {task['due_date']})")
        
        return '\n'.join(lines)
