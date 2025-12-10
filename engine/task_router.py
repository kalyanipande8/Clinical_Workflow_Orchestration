"""
Intelligent task routing system with workload balancing
"""
from datetime import datetime
from models import db, Task, User, Site
from sqlalchemy import func
import logging

logger = logging.getLogger(__name__)


class TaskRouter:
    """Intelligent task routing and assignment system"""
    
    def __init__(self):
        self.logger = logger
    
    def auto_assign_task(self, task_id, criteria=None):
        """
        Automatically assign a task to the best available user
        
        Args:
            task_id: ID of the task to assign
            criteria: Optional dict with assignment criteria
        
        Returns:
            Assigned Task object
        """
        try:
            task = Task.query.get(task_id)
            if not task:
                raise ValueError(f"Task {task_id} not found")
            
            if task.assignee_id:
                raise ValueError(f"Task {task_id} is already assigned")
            
            # Find best user for assignment
            best_user = self.find_best_assignee(task, criteria)
            
            if not best_user:
                raise ValueError("No suitable user found for assignment")
            
            # Assign task
            task.assign_to(best_user.id)
            
            self.logger.info(f"Auto-assigned task {task.task_code} to user {best_user.username}")
            return task
            
        except Exception as e:
            self.logger.error(f"Error auto-assigning task: {str(e)}")
            raise
    
    def find_best_assignee(self, task, criteria=None):
        """
        Find the best user to assign a task to based on multiple factors
        
        Factors considered:
        - Same site as task
        - Current workload
        - User role and permissions
        - Task priority
        """
        criteria = criteria or {}
        
        # Get users from the same site
        query = User.query.filter_by(
            site_id=task.site_id,
            is_active=True
        )
        
        # Filter by role if specified
        if 'role' in criteria:
            query = query.filter_by(role=criteria['role'])
        
        users = query.all()
        
        if not users:
            # Fallback to any active user
            users = User.query.filter_by(is_active=True).all()
        
        if not users:
            return None
        
        # Score each user
        user_scores = []
        for user in users:
            score = self.calculate_assignment_score(user, task)
            user_scores.append((user, score))
        
        # Sort by score (higher is better)
        user_scores.sort(key=lambda x: x[1], reverse=True)
        
        return user_scores[0][0] if user_scores else None
    
    def calculate_assignment_score(self, user, task):
        """
        Calculate assignment score for a user-task pair
        Higher score = better match
        """
        score = 100  # Base score
        
        # Factor 1: Current workload (prefer users with fewer tasks)
        active_tasks = Task.query.filter_by(
            assignee_id=user.id,
            status='in_progress'
        ).count()
        
        pending_tasks = Task.query.filter_by(
            assignee_id=user.id,
            status='assigned'
        ).count()
        
        total_workload = active_tasks + pending_tasks
        
        # Penalize heavily loaded users
        if total_workload >= 10:
            score -= 50
        elif total_workload >= 7:
            score -= 30
        elif total_workload >= 5:
            score -= 15
        else:
            score += (5 - total_workload) * 5  # Bonus for light workload
        
        # Factor 2: Same site bonus
        if user.site_id == task.site_id:
            score += 20
        
        # Factor 3: Role-based scoring
        if user.role == 'manager':
            score += 10  # Managers can handle more complex tasks
        
        # Factor 4: Priority matching
        if task.priority == 'Critical' and user.role in ['manager', 'admin']:
            score += 15  # Assign critical tasks to senior staff
        
        # Factor 5: Recent activity (prefer active users)
        if user.last_login:
            hours_since_login = (datetime.utcnow() - user.last_login).total_seconds() / 3600
            if hours_since_login < 24:
                score += 10
            elif hours_since_login > 168:  # More than a week
                score -= 20
        
        return score
    
    def balance_workload(self, site_id=None):
        """
        Balance workload across users by reassigning tasks
        
        Args:
            site_id: Optional site ID to limit balancing to specific site
        
        Returns:
            Number of tasks reassigned
        """
        try:
            # Get users
            query = User.query.filter_by(is_active=True)
            if site_id:
                query = query.filter_by(site_id=site_id)
            
            users = query.all()
            
            if len(users) < 2:
                return 0  # Need at least 2 users to balance
            
            # Calculate workload for each user
            workloads = []
            for user in users:
                task_count = Task.query.filter_by(
                    assignee_id=user.id
                ).filter(Task.status.in_(['assigned', 'in_progress'])).count()
                workloads.append((user, task_count))
            
            # Sort by workload
            workloads.sort(key=lambda x: x[1], reverse=True)
            
            # Calculate average workload
            avg_workload = sum(w[1] for w in workloads) / len(workloads)
            
            reassigned_count = 0
            
            # Reassign from overloaded to underloaded users
            for overloaded_user, task_count in workloads:
                if task_count <= avg_workload + 1:
                    break  # This user is not overloaded
                
                # Find tasks to reassign
                tasks_to_reassign = Task.query.filter_by(
                    assignee_id=overloaded_user.id,
                    status='assigned'  # Only reassign pending tasks
                ).limit(int(task_count - avg_workload)).all()
                
                for task in tasks_to_reassign:
                    # Find underloaded user
                    for underloaded_user, ul_count in reversed(workloads):
                        if ul_count < avg_workload and underloaded_user.id != overloaded_user.id:
                            task.assign_to(underloaded_user.id)
                            reassigned_count += 1
                            self.logger.info(f"Reassigned task {task.task_code} from {overloaded_user.username} to {underloaded_user.username}")
                            break
            
            db.session.commit()
            return reassigned_count
            
        except Exception as e:
            db.session.rollback()
            self.logger.error(f"Error balancing workload: {str(e)}")
            raise
    
    def get_user_workload(self, user_id):
        """Get detailed workload information for a user"""
        user = User.query.get(user_id)
        if not user:
            raise ValueError(f"User {user_id} not found")
        
        tasks = Task.query.filter_by(assignee_id=user_id).all()
        
        workload = {
            'user': user.to_dict(),
            'total_tasks': len(tasks),
            'by_status': {},
            'by_priority': {},
            'overdue_count': 0,
            'estimated_hours_remaining': 0
        }
        
        for task in tasks:
            # Count by status
            status = task.status
            workload['by_status'][status] = workload['by_status'].get(status, 0) + 1
            
            # Count by priority
            priority = task.priority
            workload['by_priority'][priority] = workload['by_priority'].get(priority, 0) + 1
            
            # Count overdue
            if task.is_overdue:
                workload['overdue_count'] += 1
            
            # Sum estimated hours for incomplete tasks
            if task.status not in ['completed', 'cancelled'] and task.estimated_hours:
                workload['estimated_hours_remaining'] += task.estimated_hours
        
        return workload
    
    def get_site_workload(self, site_id):
        """Get workload distribution across a site"""
        site = Site.query.get(site_id)
        if not site:
            raise ValueError(f"Site {site_id} not found")
        
        users = User.query.filter_by(site_id=site_id, is_active=True).all()
        
        site_workload = {
            'site': site.to_dict(),
            'total_users': len(users),
            'user_workloads': [],
            'total_tasks': 0,
            'avg_tasks_per_user': 0
        }
        
        for user in users:
            workload = self.get_user_workload(user.id)
            site_workload['user_workloads'].append(workload)
            site_workload['total_tasks'] += workload['total_tasks']
        
        if len(users) > 0:
            site_workload['avg_tasks_per_user'] = site_workload['total_tasks'] / len(users)
        
        return site_workload
    
    def suggest_reassignments(self, site_id=None):
        """Suggest task reassignments to optimize workload"""
        suggestions = []
        
        # Get overloaded users
        query = User.query.filter_by(is_active=True)
        if site_id:
            query = query.filter_by(site_id=site_id)
        
        users = query.all()
        
        for user in users:
            workload = self.get_user_workload(user.id)
            
            # User has too many tasks
            if workload['total_tasks'] > 10:
                # Find tasks that could be reassigned
                reassignable_tasks = Task.query.filter_by(
                    assignee_id=user.id,
                    status='assigned'
                ).order_by(Task.priority.desc()).all()
                
                for task in reassignable_tasks[:3]:  # Suggest top 3
                    best_user = self.find_best_assignee(task, {'exclude_user': user.id})
                    if best_user and best_user.id != user.id:
                        suggestions.append({
                            'task': task.to_dict(),
                            'current_assignee': user.to_dict(),
                            'suggested_assignee': best_user.to_dict(),
                            'reason': f'Current assignee has {workload["total_tasks"]} tasks'
                        })
        
        return suggestions
