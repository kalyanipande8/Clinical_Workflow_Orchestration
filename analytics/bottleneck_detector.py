"""
Bottleneck detection and process mining analytics
"""
from datetime import datetime, timedelta
from models import db, Workflow, Task, Site
from sqlalchemy import func, and_
import logging

logger = logging.getLogger(__name__)


class BottleneckDetector:
    """Detect bottlenecks and inefficiencies in clinical workflows"""
    
    def __init__(self):
        self.logger = logger
    
    def detect_workflow_bottlenecks(self, workflow_id):
        """
        Detect bottlenecks in a specific workflow
        
        Returns:
            List of bottleneck issues with severity and recommendations
        """
        workflow = Workflow.query.get(workflow_id)
        if not workflow:
            raise ValueError(f"Workflow {workflow_id} not found")
        
        bottlenecks = []
        
        # 1. Tasks stuck in one status for too long
        bottlenecks.extend(self._detect_stuck_tasks(workflow))
        
        # 2. Tasks blocking other tasks
        bottlenecks.extend(self._detect_blocking_tasks(workflow))
        
        # 3. Overdue tasks
        bottlenecks.extend(self._detect_overdue_tasks(workflow))
        
        # 4. Unassigned tasks
        bottlenecks.extend(self._detect_unassigned_tasks(workflow))
        
        # 5. Resource bottlenecks
        bottlenecks.extend(self._detect_resource_bottlenecks(workflow))
        
        return sorted(bottlenecks, key=lambda x: self._severity_score(x['severity']), reverse=True)
    
    def detect_site_bottlenecks(self, site_id):
        """Detect bottlenecks across all workflows at a site"""
        site = Site.query.get(site_id)
        if not site:
            raise ValueError(f"Site {site_id} not found")
        
        all_bottlenecks = []
        
        active_workflows = Workflow.query.filter_by(
            site_id=site_id,
            status='in_progress'
        ).all()
        
        for workflow in active_workflows:
            workflow_bottlenecks = self.detect_workflow_bottlenecks(workflow.id)
            all_bottlenecks.extend(workflow_bottlenecks)
        
        return all_bottlenecks
    
    def _detect_stuck_tasks(self, workflow):
        """Detect tasks stuck in one status for too long"""
        bottlenecks = []
        threshold_hours = 24
        
        for task in workflow.tasks:
            if task.status in ['pending', 'assigned', 'in_progress']:
                time_in_status = (datetime.utcnow() - task.updated_at).total_seconds() / 3600
                
                if time_in_status > threshold_hours:
                    severity = 'critical' if time_in_status > 72 else 'high' if time_in_status > 48 else 'medium'
                    
                    bottlenecks.append({
                        'type': 'stuck_task',
                        'task': task.to_dict(),
                        'workflow_id': workflow.id,
                        'workflow_name': workflow.name,
                        'issue': f'Task stuck in {task.status} status',
                        'hours_stuck': round(time_in_status, 2),
                        'severity': severity,
                        'recommendation': f'Review task with assignee or reassign. Task has been {task.status} for {int(time_in_status)} hours.'
                    })
        
        return bottlenecks
    
    def _detect_blocking_tasks(self, workflow):
        """Detect tasks that are blocking other tasks"""
        bottlenecks = []
        
        for task in workflow.tasks:
            if task.status != 'completed':
                # Find tasks that depend on this one
                blocked_tasks = [
                    t for t in workflow.tasks 
                    if task.id in t.dependencies and t.status != 'completed'
                ]
                
                if len(blocked_tasks) > 0:
                    severity = 'critical' if len(blocked_tasks) > 3 else 'high' if len(blocked_tasks) > 1 else 'medium'
                    
                    bottlenecks.append({
                        'type': 'blocking_task',
                        'task': task.to_dict(),
                        'workflow_id': workflow.id,
                        'workflow_name': workflow.name,
                        'issue': f'Task is blocking {len(blocked_tasks)} other tasks',
                        'blocked_count': len(blocked_tasks),
                        'blocked_tasks': [t.title for t in blocked_tasks],
                        'severity': severity,
                        'recommendation': f'Prioritize completion of this task to unblock {len(blocked_tasks)} dependent tasks.'
                    })
        
        return bottlenecks
    
    def _detect_overdue_tasks(self, workflow):
        """Detect overdue tasks"""
        bottlenecks = []
        
        for task in workflow.tasks:
            if task.is_overdue:
                hours_overdue = (datetime.utcnow() - task.due_date).total_seconds() / 3600
                severity = 'critical' if hours_overdue > 48 else 'high'
                
                bottlenecks.append({
                    'type': 'overdue_task',
                    'task': task.to_dict(),
                    'workflow_id': workflow.id,
                    'workflow_name': workflow.name,
                    'issue': 'Task is overdue',
                    'hours_overdue': round(hours_overdue, 2),
                    'severity': severity,
                    'recommendation': f'Immediate action required. Task is {int(hours_overdue)} hours overdue.'
                })
        
        return bottlenecks
    
    def _detect_unassigned_tasks(self, workflow):
        """Detect unassigned tasks that should be assigned"""
        bottlenecks = []
        
        for task in workflow.tasks:
            if not task.assignee_id and task.can_start():
                # Task can start but has no assignee
                severity = 'high' if task.priority in ['Critical', 'High'] else 'medium'
                
                bottlenecks.append({
                    'type': 'unassigned_task',
                    'task': task.to_dict(),
                    'workflow_id': workflow.id,
                    'workflow_name': workflow.name,
                    'issue': 'Task is ready to start but not assigned',
                    'severity': severity,
                    'recommendation': 'Assign this task to an available team member immediately.'
                })
        
        return bottlenecks
    
    def _detect_resource_bottlenecks(self, workflow):
        """Detect resource allocation issues"""
        bottlenecks = []
        
        # Check if one user has too many tasks in this workflow
        from collections import Counter
        
        assignee_counts = Counter()
        for task in workflow.tasks:
            if task.assignee_id and task.status in ['assigned', 'in_progress']:
                assignee_counts[task.assignee_id] += 1
        
        for assignee_id, count in assignee_counts.items():
            if count > 5:  # One person has more than 5 active tasks
                from models import User
                user = User.query.get(assignee_id)
                
                bottlenecks.append({
                    'type': 'resource_overload',
                    'workflow_id': workflow.id,
                    'workflow_name': workflow.name,
                    'issue': f'User {user.full_name if user else assignee_id} is overloaded',
                    'task_count': count,
                    'user_id': assignee_id,
                    'user_name': user.full_name if user else 'Unknown',
                    'severity': 'high' if count > 7 else 'medium',
                    'recommendation': f'Redistribute {count - 3} tasks to other team members.'
                })
        
        return bottlenecks
    
    def _severity_score(self, severity):
        """Convert severity to numeric score for sorting"""
        scores = {
            'critical': 4,
            'high': 3,
            'medium': 2,
            'low': 1
        }
        return scores.get(severity, 0)
    
    def analyze_workflow_efficiency(self, workflow_id):
        """Analyze overall workflow efficiency"""
        workflow = Workflow.query.get(workflow_id)
        if not workflow:
            raise ValueError(f"Workflow {workflow_id} not found")
        
        total_tasks = len(workflow.tasks)
        if total_tasks == 0:
            return None
        
        completed_tasks = sum(1 for t in workflow.tasks if t.status == 'completed')
        in_progress_tasks = sum(1 for t in workflow.tasks if t.status == 'in_progress')
        blocked_tasks = sum(1 for t in workflow.tasks if t.is_blocked)
        overdue_tasks = sum(1 for t in workflow.tasks if t.is_overdue)
        
        # Calculate average task completion time
        completed_with_times = [
            t for t in workflow.tasks 
            if t.status == 'completed' and t.started_at and t.completed_at
        ]
        
        avg_task_hours = 0
        if completed_with_times:
            total_hours = sum(t.actual_hours for t in completed_with_times if t.actual_hours)
            avg_task_hours = total_hours / len(completed_with_times) if completed_with_times else 0
        
        # Calculate efficiency score (0-100)
        efficiency_score = 100
        
        # Penalties
        if total_tasks > 0:
            efficiency_score -= (blocked_tasks / total_tasks) * 30  # Blocked tasks penalty
            efficiency_score -= (overdue_tasks / total_tasks) * 40  # Overdue tasks penalty
        
        # Bonus for progress
        if workflow.progress_percentage > 50:
            efficiency_score += 10
        
        efficiency_score = max(0, min(100, efficiency_score))
        
        return {
            'workflow': workflow.to_dict(),
            'total_tasks': total_tasks,
            'completed_tasks': completed_tasks,
            'in_progress_tasks': in_progress_tasks,
            'blocked_tasks': blocked_tasks,
            'overdue_tasks': overdue_tasks,
            'completion_rate': round((completed_tasks / total_tasks) * 100, 2),
            'avg_task_completion_hours': round(avg_task_hours, 2),
            'efficiency_score': round(efficiency_score, 2),
            'status': self._get_efficiency_status(efficiency_score)
        }
    
    def _get_efficiency_status(self, score):
        """Get efficiency status based on score"""
        if score >= 80:
            return 'excellent'
        elif score >= 60:
            return 'good'
        elif score >= 40:
            return 'fair'
        else:
            return 'poor'
    
    def get_site_efficiency_report(self, site_id):
        """Generate efficiency report for a site"""
        site = Site.query.get(site_id)
        if not site:
            raise ValueError(f"Site {site_id} not found")
        
        workflows = Workflow.query.filter_by(site_id=site_id).all()
        
        if not workflows:
            return None
        
        total_workflows = len(workflows)
        active_workflows = sum(1 for w in workflows if w.status == 'in_progress')
        completed_workflows = sum(1 for w in workflows if w.status == 'completed')
        
        # Calculate average efficiency across workflows
        efficiency_scores = []
        for workflow in workflows:
            if workflow.status in ['in_progress', 'completed']:
                analysis = self.analyze_workflow_efficiency(workflow.id)
                if analysis:
                    efficiency_scores.append(analysis['efficiency_score'])
        
        avg_efficiency = sum(efficiency_scores) / len(efficiency_scores) if efficiency_scores else 0
        
        return {
            'site': site.to_dict(),
            'total_workflows': total_workflows,
            'active_workflows': active_workflows,
            'completed_workflows': completed_workflows,
            'completion_rate': round((completed_workflows / total_workflows) * 100, 2) if total_workflows > 0 else 0,
            'avg_efficiency_score': round(avg_efficiency, 2),
            'status': self._get_efficiency_status(avg_efficiency)
        }
