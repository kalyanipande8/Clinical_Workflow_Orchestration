"""
Workflow orchestration engine for clinical processes
"""
from datetime import datetime, timedelta
from models import db, Workflow, Task, Site
import logging

logger = logging.getLogger(__name__)


class WorkflowEngine:
    """Core workflow orchestration engine"""
    
    def __init__(self):
        self.logger = logger
    
    def create_workflow(self, workflow_data, tasks_data=None):
        """
        Create a new workflow with optional tasks
        
        Args:
            workflow_data: Dictionary with workflow information
            tasks_data: Optional list of task dictionaries
        
        Returns:
            Created Workflow object
        """
        try:
            # Create workflow
            workflow = Workflow(
                workflow_code=workflow_data['workflow_code'],
                name=workflow_data['name'],
                description=workflow_data.get('description'),
                workflow_type=workflow_data.get('workflow_type'),
                category=workflow_data.get('category'),
                site_id=workflow_data['site_id'],
                priority=workflow_data.get('priority', 'Medium'),
                estimated_duration_hours=workflow_data.get('estimated_duration_hours'),
                deadline=workflow_data.get('deadline')
            )
            
            # Set stages if provided
            if 'stages' in workflow_data:
                workflow.stages = workflow_data['stages']
            
            db.session.add(workflow)
            db.session.flush()  # Get workflow ID
            
            # Create tasks if provided
            if tasks_data:
                for task_data in tasks_data:
                    self.create_task(workflow.id, task_data)
            
            db.session.commit()
            
            self.logger.info(f"Created workflow {workflow.workflow_code}")
            return workflow
            
        except Exception as e:
            db.session.rollback()
            self.logger.error(f"Error creating workflow: {str(e)}")
            raise
    
    def create_task(self, workflow_id, task_data):
        """
        Create a task for a workflow
        
        Args:
            workflow_id: ID of the parent workflow
            task_data: Dictionary with task information
        
        Returns:
            Created Task object
        """
        try:
            workflow = Workflow.query.get(workflow_id)
            if not workflow:
                raise ValueError(f"Workflow {workflow_id} not found")
            
            task = Task(
                task_code=task_data['task_code'],
                title=task_data['title'],
                description=task_data.get('description'),
                workflow_id=workflow_id,
                site_id=workflow.site_id,
                stage=task_data.get('stage'),
                created_by=task_data['created_by'],
                priority=task_data.get('priority', workflow.priority),
                estimated_hours=task_data.get('estimated_hours'),
                due_date=task_data.get('due_date')
            )
            
            # Set dependencies if provided
            if 'dependencies' in task_data:
                task.dependencies = task_data['dependencies']
            
            db.session.add(task)
            db.session.commit()
            
            self.logger.info(f"Created task {task.task_code} for workflow {workflow.workflow_code}")
            return task
            
        except Exception as e:
            db.session.rollback()
            self.logger.error(f"Error creating task: {str(e)}")
            raise
    
    def start_workflow(self, workflow_id):
        """Start a workflow"""
        try:
            workflow = Workflow.query.get(workflow_id)
            if not workflow:
                raise ValueError(f"Workflow {workflow_id} not found")
            
            if workflow.status != 'pending':
                raise ValueError(f"Workflow {workflow_id} is already {workflow.status}")
            
            workflow.status = 'in_progress'
            workflow.started_at = datetime.utcnow()
            
            # Start tasks that have no dependencies
            for task in workflow.tasks:
                if task.can_start() and task.status == 'pending':
                    task.status = 'assigned' if task.assignee_id else 'pending'
            
            db.session.commit()
            
            self.logger.info(f"Started workflow {workflow.workflow_code}")
            return workflow
            
        except Exception as e:
            db.session.rollback()
            self.logger.error(f"Error starting workflow: {str(e)}")
            raise
    
    def complete_workflow(self, workflow_id):
        """Complete a workflow"""
        try:
            workflow = Workflow.query.get(workflow_id)
            if not workflow:
                raise ValueError(f"Workflow {workflow_id} not found")
            
            # Check if all tasks are completed
            incomplete_tasks = [t for t in workflow.tasks if t.status != 'completed']
            if incomplete_tasks:
                raise ValueError(f"Cannot complete workflow: {len(incomplete_tasks)} tasks still incomplete")
            
            workflow.status = 'completed'
            workflow.completed_at = datetime.utcnow()
            workflow.calculate_duration()
            workflow.progress_percentage = 100.0
            
            # Update site metrics
            workflow.site.update_metrics()
            
            db.session.commit()
            
            self.logger.info(f"Completed workflow {workflow.workflow_code}")
            return workflow
            
        except Exception as e:
            db.session.rollback()
            self.logger.error(f"Error completing workflow: {str(e)}")
            raise
    
    def cancel_workflow(self, workflow_id, reason=None):
        """Cancel a workflow"""
        try:
            workflow = Workflow.query.get(workflow_id)
            if not workflow:
                raise ValueError(f"Workflow {workflow_id} not found")
            
            workflow.status = 'cancelled'
            
            # Cancel all incomplete tasks
            for task in workflow.tasks:
                if task.status not in ['completed', 'cancelled']:
                    task.status = 'cancelled'
            
            db.session.commit()
            
            self.logger.info(f"Cancelled workflow {workflow.workflow_code}")
            return workflow
            
        except Exception as e:
            db.session.rollback()
            self.logger.error(f"Error cancelling workflow: {str(e)}")
            raise
    
    def get_workflow_status(self, workflow_id):
        """Get detailed workflow status"""
        workflow = Workflow.query.get(workflow_id)
        if not workflow:
            raise ValueError(f"Workflow {workflow_id} not found")
        
        total_tasks = len(workflow.tasks)
        completed_tasks = sum(1 for t in workflow.tasks if t.status == 'completed')
        in_progress_tasks = sum(1 for t in workflow.tasks if t.status == 'in_progress')
        blocked_tasks = sum(1 for t in workflow.tasks if t.is_blocked)
        overdue_tasks = sum(1 for t in workflow.tasks if t.is_overdue)
        
        return {
            'workflow': workflow.to_dict(),
            'task_summary': {
                'total': total_tasks,
                'completed': completed_tasks,
                'in_progress': in_progress_tasks,
                'blocked': blocked_tasks,
                'overdue': overdue_tasks,
                'completion_rate': (completed_tasks / total_tasks * 100) if total_tasks > 0 else 0
            }
        }
    
    def get_bottlenecks(self, workflow_id):
        """Identify bottlenecks in a workflow"""
        workflow = Workflow.query.get(workflow_id)
        if not workflow:
            raise ValueError(f"Workflow {workflow_id} not found")
        
        bottlenecks = []
        
        for task in workflow.tasks:
            # Task stuck in one status for too long
            if task.status in ['pending', 'assigned', 'in_progress']:
                time_in_status = (datetime.utcnow() - task.updated_at).total_seconds() / 3600
                
                if time_in_status > 24:  # Stuck for more than 24 hours
                    bottlenecks.append({
                        'task': task.to_dict(),
                        'issue': 'stuck_in_status',
                        'hours_stuck': round(time_in_status, 2),
                        'severity': 'high' if time_in_status > 48 else 'medium'
                    })
            
            # Task blocking other tasks
            if task.status != 'completed':
                blocked_by_this = Task.query.filter(
                    Task.workflow_id == workflow_id,
                    Task.depends_on.contains(str(task.id))
                ).all()
                
                if len(blocked_by_this) > 0:
                    bottlenecks.append({
                        'task': task.to_dict(),
                        'issue': 'blocking_tasks',
                        'blocked_count': len(blocked_by_this),
                        'severity': 'high' if len(blocked_by_this) > 2 else 'medium'
                    })
        
        return bottlenecks
    
    def get_value_opportunities(self, site_id=None):
        """Identify value opportunities for optimization"""
        opportunities = []
        
        # Query workflows
        query = Workflow.query
        if site_id:
            query = query.filter_by(site_id=site_id)
        
        workflows = query.filter(Workflow.status.in_(['in_progress', 'on_hold'])).all()
        
        for workflow in workflows:
            # Opportunity: Overdue workflows
            if workflow.is_overdue:
                opportunities.append({
                    'type': 'overdue_workflow',
                    'workflow': workflow.to_dict(),
                    'impact': 'high',
                    'recommendation': 'Prioritize completion or reassign resources'
                })
            
            # Opportunity: Workflows with many blocked tasks
            blocked_count = sum(1 for t in workflow.tasks if t.is_blocked)
            if blocked_count > 3:
                opportunities.append({
                    'type': 'high_blocked_tasks',
                    'workflow': workflow.to_dict(),
                    'blocked_count': blocked_count,
                    'impact': 'medium',
                    'recommendation': 'Review task dependencies and unblock critical path'
                })
            
            # Opportunity: Slow progress
            if workflow.progress_percentage < 50 and workflow.started_at:
                time_elapsed = (datetime.utcnow() - workflow.started_at).total_seconds() / 3600
                if time_elapsed > (workflow.estimated_duration_hours or 48) * 0.75:
                    opportunities.append({
                        'type': 'slow_progress',
                        'workflow': workflow.to_dict(),
                        'progress': workflow.progress_percentage,
                        'impact': 'medium',
                        'recommendation': 'Investigate delays and add resources if needed'
                    })
        
        return opportunities
