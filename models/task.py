"""
Task model for workflow task management
"""
from datetime import datetime
from models.user import db
import json


class Task(db.Model):
    """Task model for workflow tasks"""
    __tablename__ = 'tasks'
    
    id = db.Column(db.Integer, primary_key=True)
    task_code = db.Column(db.String(50), unique=True, nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    
    # Workflow association
    workflow_id = db.Column(db.Integer, db.ForeignKey('workflows.id'), nullable=False)
    site_id = db.Column(db.Integer, db.ForeignKey('sites.id'), nullable=False)
    stage = db.Column(db.String(100))  # Which workflow stage this task belongs to
    
    # Assignment
    assignee_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    # Status and priority
    status = db.Column(db.String(20), default='pending', index=True)  # pending, assigned, in_progress, completed, cancelled
    priority = db.Column(db.String(20), default='Medium')  # Low, Medium, High, Critical
    
    # Dependencies
    depends_on = db.Column(db.Text)  # JSON array of task IDs that must be completed first
    
    # Timing
    estimated_hours = db.Column(db.Float)
    actual_hours = db.Column(db.Float)
    due_date = db.Column(db.DateTime, index=True)
    
    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    assigned_at = db.Column(db.DateTime)
    started_at = db.Column(db.DateTime)
    completed_at = db.Column(db.DateTime)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Task data
    task_data = db.Column(db.Text)  # JSON for task-specific data
    notes = db.Column(db.Text)
    
    # Relationships
    workflow = db.relationship('Workflow', back_populates='tasks')
    site = db.relationship('Site', back_populates='tasks')
    assignee = db.relationship('User', back_populates='assigned_tasks', foreign_keys=[assignee_id])
    creator = db.relationship('User', back_populates='created_tasks', foreign_keys=[created_by])
    
    @property
    def dependencies(self):
        """Get task dependencies as list"""
        if self.depends_on:
            return json.loads(self.depends_on)
        return []
    
    @dependencies.setter
    def dependencies(self, value):
        """Set task dependencies from list"""
        self.depends_on = json.dumps(value)
    
    @property
    def is_overdue(self):
        """Check if task is overdue"""
        if self.due_date and self.status not in ['completed', 'cancelled']:
            return datetime.utcnow() > self.due_date
        return False
    
    @property
    def time_remaining_hours(self):
        """Calculate hours remaining until due date"""
        if self.due_date and self.status not in ['completed', 'cancelled']:
            delta = self.due_date - datetime.utcnow()
            return max(0, delta.total_seconds() / 3600)
        return None
    
    @property
    def is_blocked(self):
        """Check if task is blocked by dependencies"""
        if not self.dependencies:
            return False
        
        # Check if all dependencies are completed
        for dep_id in self.dependencies:
            dep_task = Task.query.get(dep_id)
            if not dep_task or dep_task.status != 'completed':
                return True
        return False
    
    def can_start(self):
        """Check if task can be started (dependencies met)"""
        return not self.is_blocked
    
    def assign_to(self, user_id):
        """Assign task to a user"""
        self.assignee_id = user_id
        self.assigned_at = datetime.utcnow()
        if self.status == 'pending':
            self.status = 'assigned'
        db.session.commit()
    
    def start(self):
        """Start task"""
        if self.can_start():
            self.status = 'in_progress'
            self.started_at = datetime.utcnow()
            db.session.commit()
            return True
        return False
    
    def complete(self):
        """Complete task"""
        self.status = 'completed'
        self.completed_at = datetime.utcnow()
        
        # Calculate actual hours
        if self.started_at:
            delta = self.completed_at - self.started_at
            self.actual_hours = delta.total_seconds() / 3600
        
        db.session.commit()
        
        # Update workflow progress
        self.workflow.update_progress()
    
    def to_dict(self):
        """Convert to dictionary"""
        return {
            'id': self.id,
            'task_code': self.task_code,
            'title': self.title,
            'description': self.description,
            'workflow_id': self.workflow_id,
            'workflow_name': self.workflow.name if self.workflow else None,
            'site_id': self.site_id,
            'site_name': self.site.name if self.site else None,
            'stage': self.stage,
            'assignee_id': self.assignee_id,
            'assignee_name': self.assignee.full_name if self.assignee else None,
            'created_by': self.created_by,
            'creator_name': self.creator.full_name if self.creator else None,
            'status': self.status,
            'priority': self.priority,
            'dependencies': self.dependencies,
            'is_blocked': self.is_blocked,
            'estimated_hours': self.estimated_hours,
            'actual_hours': round(self.actual_hours, 2) if self.actual_hours else None,
            'due_date': self.due_date.isoformat() if self.due_date else None,
            'is_overdue': self.is_overdue,
            'time_remaining_hours': round(self.time_remaining_hours, 2) if self.time_remaining_hours else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'assigned_at': self.assigned_at.isoformat() if self.assigned_at else None,
            'started_at': self.started_at.isoformat() if self.started_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
            'notes': self.notes
        }
    
    def __repr__(self):
        return f'<Task {self.task_code}: {self.title}>'
