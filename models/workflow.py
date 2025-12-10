"""
Workflow model for clinical process orchestration
"""
from datetime import datetime
from models.user import db
import json


class Workflow(db.Model):
    """Workflow model for clinical processes"""
    __tablename__ = 'workflows'
    
    id = db.Column(db.Integer, primary_key=True)
    workflow_code = db.Column(db.String(50), unique=True, nullable=False, index=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    
    # Workflow type and category
    workflow_type = db.Column(db.String(50))  # patient_enrollment, data_collection, monitoring, etc.
    category = db.Column(db.String(50))  # clinical_trial, patient_care, administrative
    
    # Site association
    site_id = db.Column(db.Integer, db.ForeignKey('sites.id'), nullable=False)
    
    # Status and progress
    status = db.Column(db.String(20), default='pending', index=True)  # pending, in_progress, completed, cancelled, on_hold
    current_stage = db.Column(db.String(100))
    progress_percentage = db.Column(db.Float, default=0.0)
    
    # Priority
    priority = db.Column(db.String(20), default='Medium')  # Low, Medium, High, Critical
    
    # Workflow definition (JSON)
    stages_definition = db.Column(db.Text)  # JSON array of stages
    
    # Timing
    estimated_duration_hours = db.Column(db.Float)
    actual_duration_hours = db.Column(db.Float)
    deadline = db.Column(db.DateTime)
    
    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    started_at = db.Column(db.DateTime)
    completed_at = db.Column(db.DateTime)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Metadata
    metadata = db.Column(db.Text)  # JSON for additional custom fields
    
    # Relationships
    site = db.relationship('Site', back_populates='workflows')
    tasks = db.relationship('Task', back_populates='workflow', cascade='all, delete-orphan')
    
    @property
    def stages(self):
        """Get workflow stages as list"""
        if self.stages_definition:
            return json.loads(self.stages_definition)
        return []
    
    @stages.setter
    def stages(self, value):
        """Set workflow stages from list"""
        self.stages_definition = json.dumps(value)
    
    @property
    def is_overdue(self):
        """Check if workflow is overdue"""
        if self.deadline and self.status not in ['completed', 'cancelled']:
            return datetime.utcnow() > self.deadline
        return False
    
    @property
    def time_remaining_hours(self):
        """Calculate hours remaining until deadline"""
        if self.deadline and self.status not in ['completed', 'cancelled']:
            delta = self.deadline - datetime.utcnow()
            return max(0, delta.total_seconds() / 3600)
        return None
    
    def calculate_progress(self):
        """Calculate workflow progress based on completed tasks"""
        if not self.tasks:
            return 0.0
        
        completed_tasks = sum(1 for task in self.tasks if task.status == 'completed')
        return (completed_tasks / len(self.tasks)) * 100
    
    def update_progress(self):
        """Update progress percentage"""
        self.progress_percentage = self.calculate_progress()
        
        # Update status based on progress
        if self.progress_percentage == 100:
            self.status = 'completed'
            if not self.completed_at:
                self.completed_at = datetime.utcnow()
                self.calculate_duration()
        elif self.progress_percentage > 0 and self.status == 'pending':
            self.status = 'in_progress'
            if not self.started_at:
                self.started_at = datetime.utcnow()
        
        db.session.commit()
    
    def calculate_duration(self):
        """Calculate actual workflow duration"""
        if self.started_at and self.completed_at:
            delta = self.completed_at - self.started_at
            self.actual_duration_hours = delta.total_seconds() / 3600
    
    def to_dict(self, include_tasks=False):
        """Convert to dictionary"""
        data = {
            'id': self.id,
            'workflow_code': self.workflow_code,
            'name': self.name,
            'description': self.description,
            'workflow_type': self.workflow_type,
            'category': self.category,
            'site_id': self.site_id,
            'site_name': self.site.name if self.site else None,
            'status': self.status,
            'current_stage': self.current_stage,
            'progress_percentage': round(self.progress_percentage, 2),
            'priority': self.priority,
            'stages': self.stages,
            'estimated_duration_hours': self.estimated_duration_hours,
            'actual_duration_hours': round(self.actual_duration_hours, 2) if self.actual_duration_hours else None,
            'deadline': self.deadline.isoformat() if self.deadline else None,
            'is_overdue': self.is_overdue,
            'time_remaining_hours': round(self.time_remaining_hours, 2) if self.time_remaining_hours else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'started_at': self.started_at.isoformat() if self.started_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None
        }
        
        if include_tasks:
            data['tasks'] = [task.to_dict() for task in self.tasks]
        
        return data
    
    def __repr__(self):
        return f'<Workflow {self.workflow_code}: {self.name}>'
