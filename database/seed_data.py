"""
Seed database with sample data for demonstration
"""
from models import db, User, Site, Workflow, Task
from datetime import datetime, timedelta
import random


def seed_database():
    """Seed database with sample data"""
    print("Seeding database...")
    
    # Create admin user
    admin = User(
        username='admin',
        email='admin@clinicalworkflow.com',
        first_name='Admin',
        last_name='User',
        role='admin',
        is_active=True,
        is_verified=True
    )
    admin.set_password('admin123')
    db.session.add(admin)
    
    # Create sample sites (50+ sites)
    sites = []
    site_types = ['hospital', 'clinic', 'research_center', 'medical_center']
    states = ['CA', 'NY', 'TX', 'FL', 'IL', 'PA', 'OH', 'GA', 'NC', 'MI']
    
    for i in range(1, 55):
        site = Site(
            site_code=f'SITE{i:03d}',
            name=f'Clinical Site {i}',
            address=f'{random.randint(100, 9999)} Medical Drive',
            city=f'City {i}',
            state=random.choice(states),
            country='USA',
            postal_code=f'{random.randint(10000, 99999)}',
            phone=f'+1-555-{random.randint(1000, 9999)}',
            email=f'site{i}@clinicalworkflow.com',
            site_type=random.choice(site_types),
            capacity=random.randint(50, 500),
            status='active'
        )
        sites.append(site)
        db.session.add(site)
    
    db.session.flush()
    
    # Create users for each site
    users = [admin]
    for site in sites[:10]:  # Create users for first 10 sites
        # Manager
        manager = User(
            username=f'manager_{site.site_code.lower()}',
            email=f'manager.{site.site_code.lower()}@clinicalworkflow.com',
            first_name='Manager',
            last_name=site.site_code,
            role='manager',
            site_id=site.id,
            is_active=True,
            is_verified=True
        )
        manager.set_password('password123')
        users.append(manager)
        db.session.add(manager)
        
        # Regular users
        for j in range(1, 4):
            user = User(
                username=f'user_{site.site_code.lower()}_{j}',
                email=f'user{j}.{site.site_code.lower()}@clinicalworkflow.com',
                first_name=f'User{j}',
                last_name=site.site_code,
                role='user',
                site_id=site.id,
                is_active=True,
                is_verified=True
            )
            user.set_password('password123')
            users.append(user)
            db.session.add(user)
    
    db.session.flush()
    
    # Create sample workflows
    workflow_types = ['patient_enrollment', 'data_collection', 'monitoring', 'reporting', 'quality_assurance']
    priorities = ['Low', 'Medium', 'High', 'Critical']
    
    workflows = []
    for i, site in enumerate(sites[:20]):  # Create workflows for first 20 sites
        for j in range(1, random.randint(2, 5)):
            workflow = Workflow(
                workflow_code=f'WF-{site.site_code}-{j:03d}',
                name=f'{random.choice(workflow_types).replace("_", " ").title()} Workflow {j}',
                description=f'Clinical workflow for {site.name}',
                workflow_type=random.choice(workflow_types),
                category='clinical_trial',
                site_id=site.id,
                status=random.choice(['pending', 'in_progress', 'completed']),
                priority=random.choice(priorities),
                estimated_duration_hours=random.randint(24, 168),
                created_at=datetime.utcnow() - timedelta(days=random.randint(1, 30))
            )
            
            # Set stages
            workflow.stages = [
                'Initiation',
                'Data Collection',
                'Review',
                'Approval',
                'Completion'
            ]
            
            # Set deadline
            workflow.deadline = datetime.utcnow() + timedelta(days=random.randint(7, 30))
            
            if workflow.status == 'in_progress':
                workflow.started_at = workflow.created_at + timedelta(hours=random.randint(1, 24))
                workflow.current_stage = random.choice(workflow.stages)
            elif workflow.status == 'completed':
                workflow.started_at = workflow.created_at + timedelta(hours=random.randint(1, 24))
                workflow.completed_at = workflow.started_at + timedelta(hours=random.randint(24, 120))
                workflow.calculate_duration()
            
            workflows.append(workflow)
            db.session.add(workflow)
    
    db.session.flush()
    
    # Create tasks for workflows
    task_titles = [
        'Review patient consent forms',
        'Collect baseline data',
        'Schedule follow-up visit',
        'Enter data into system',
        'Verify data quality',
        'Submit report to sponsor',
        'Conduct site monitoring',
        'Update regulatory documents',
        'Train site staff',
        'Prepare for audit'
    ]
    
    for workflow in workflows:
        site_users = [u for u in users if u.site_id == workflow.site_id and u.role != 'admin']
        if not site_users:
            site_users = [admin]
        
        num_tasks = random.randint(3, 8)
        for i in range(num_tasks):
            task = Task(
                task_code=f'{workflow.workflow_code}-T{i+1:02d}',
                title=random.choice(task_titles),
                description=f'Task {i+1} for workflow {workflow.name}',
                workflow_id=workflow.id,
                site_id=workflow.site_id,
                stage=random.choice(workflow.stages),
                created_by=random.choice(site_users).id,
                priority=workflow.priority,
                estimated_hours=random.randint(2, 16),
                created_at=workflow.created_at + timedelta(hours=i)
            )
            
            # Set due date
            task.due_date = workflow.created_at + timedelta(days=random.randint(3, 20))
            
            # Assign task
            if random.random() > 0.2:  # 80% assigned
                task.assignee_id = random.choice(site_users).id
                task.assigned_at = task.created_at + timedelta(hours=random.randint(1, 12))
                task.status = random.choice(['assigned', 'in_progress', 'completed'])
                
                if task.status == 'in_progress':
                    task.started_at = task.assigned_at + timedelta(hours=random.randint(1, 24))
                elif task.status == 'completed':
                    task.started_at = task.assigned_at + timedelta(hours=random.randint(1, 24))
                    task.completed_at = task.started_at + timedelta(hours=random.randint(1, 12))
                    if task.started_at and task.completed_at:
                        task.actual_hours = (task.completed_at - task.started_at).total_seconds() / 3600
            
            db.session.add(task)
        
        # Update workflow progress
        workflow.update_progress()
    
    # Update site metrics
    for site in sites[:20]:
        site.update_metrics()
    
    db.session.commit()
    
    print(f"Database seeded successfully!")
    print(f"- Created {len(sites)} sites")
    print(f"- Created {len(users)} users")
    print(f"- Created {len(workflows)} workflows")
    print(f"- Created tasks for all workflows")
    print("\nDefault credentials:")
    print("  Username: admin")
    print("  Password: admin123")
