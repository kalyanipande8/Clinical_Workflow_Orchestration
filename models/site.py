"""
Site model for managing clinical sites
"""
from datetime import datetime
from models.user import db


class Site(db.Model):
    """Site model for clinical locations"""
    __tablename__ = 'sites'
    
    id = db.Column(db.Integer, primary_key=True)
    site_code = db.Column(db.String(20), unique=True, nullable=False, index=True)
    name = db.Column(db.String(200), nullable=False)
    
    # Location information
    address = db.Column(db.String(255))
    city = db.Column(db.String(100))
    state = db.Column(db.String(50))
    country = db.Column(db.String(100))
    postal_code = db.Column(db.String(20))
    
    # Contact information
    phone = db.Column(db.String(20))
    email = db.Column(db.String(120))
    
    # Site details
    site_type = db.Column(db.String(50))  # hospital, clinic, research_center, etc.
    capacity = db.Column(db.Integer)  # Number of patients/subjects
    status = db.Column(db.String(20), default='active')  # active, inactive, pending
    
    # Performance metrics
    total_workflows = db.Column(db.Integer, default=0)
    completed_workflows = db.Column(db.Integer, default=0)
    avg_completion_time_hours = db.Column(db.Float)
    
    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    users = db.relationship('User', back_populates='site')
    workflows = db.relationship('Workflow', back_populates='site')
    tasks = db.relationship('Task', back_populates='site')
    
    @property
    def completion_rate(self):
        """Calculate workflow completion rate"""
        if self.total_workflows == 0:
            return 0.0
        return (self.completed_workflows / self.total_workflows) * 100
    
    @property
    def active_workflows(self):
        """Get count of active workflows"""
        return self.total_workflows - self.completed_workflows
    
    def update_metrics(self):
        """Update site performance metrics"""
        from models.workflow import Workflow
        from sqlalchemy import func
        
        # Count workflows
        self.total_workflows = Workflow.query.filter_by(site_id=self.id).count()
        self.completed_workflows = Workflow.query.filter_by(
            site_id=self.id, 
            status='completed'
        ).count()
        
        # Calculate average completion time
        completed = Workflow.query.filter_by(
            site_id=self.id, 
            status='completed'
        ).filter(Workflow.completed_at.isnot(None)).all()
        
        if completed:
            total_hours = sum([
                (w.completed_at - w.created_at).total_seconds() / 3600 
                for w in completed
            ])
            self.avg_completion_time_hours = total_hours / len(completed)
        
        db.session.commit()
    
    def to_dict(self, include_metrics=True):
        """Convert to dictionary"""
        data = {
            'id': self.id,
            'site_code': self.site_code,
            'name': self.name,
            'address': self.address,
            'city': self.city,
            'state': self.state,
            'country': self.country,
            'postal_code': self.postal_code,
            'phone': self.phone,
            'email': self.email,
            'site_type': self.site_type,
            'capacity': self.capacity,
            'status': self.status,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }
        
        if include_metrics:
            data.update({
                'total_workflows': self.total_workflows,
                'completed_workflows': self.completed_workflows,
                'active_workflows': self.active_workflows,
                'completion_rate': round(self.completion_rate, 2),
                'avg_completion_time_hours': round(self.avg_completion_time_hours, 2) if self.avg_completion_time_hours else None
            })
        
        return data
    
    def __repr__(self):
        return f'<Site {self.site_code}: {self.name}>'
