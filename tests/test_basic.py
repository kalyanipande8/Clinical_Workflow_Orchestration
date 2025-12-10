"""
Basic tests for Clinical Workflow Orchestration Tool
"""
import pytest
from app import app
from models import db, User, Site, Workflow, Task
from config import config


@pytest.fixture
def client():
    """Create test client"""
    app.config.from_object(config['testing'])
    
    with app.app_context():
        db.create_all()
        yield app.test_client()
        db.drop_all()


def test_app_exists(client):
    """Test that app exists"""
    assert app is not None


def test_app_is_testing(client):
    """Test that app is in testing mode"""
    assert app.config['TESTING']


def test_index_route(client):
    """Test index route"""
    response = client.get('/')
    assert response.status_code == 200


def test_login_page_loads(client):
    """Test login page loads"""
    response = client.get('/')
    assert b'Clinical Workflow Orchestration' in response.data


def test_api_auth_login_invalid(client):
    """Test login with invalid credentials"""
    response = client.post('/api/auth/login', json={
        'username': 'invalid',
        'password': 'invalid'
    })
    assert response.status_code == 401


def test_create_user():
    """Test user creation"""
    with app.app_context():
        db.create_all()
        
        user = User(
            username='testuser',
            email='test@example.com',
            role='user'
        )
        user.set_password('password123')
        
        db.session.add(user)
        db.session.commit()
        
        assert user.id is not None
        assert user.check_password('password123')
        assert not user.check_password('wrongpassword')
        
        db.drop_all()


def test_create_site():
    """Test site creation"""
    with app.app_context():
        db.create_all()
        
        site = Site(
            site_code='TEST001',
            name='Test Site',
            city='Test City',
            state='CA',
            status='active'
        )
        
        db.session.add(site)
        db.session.commit()
        
        assert site.id is not None
        assert site.site_code == 'TEST001'
        
        db.drop_all()


def test_create_workflow():
    """Test workflow creation"""
    with app.app_context():
        db.create_all()
        
        site = Site(site_code='TEST001', name='Test Site')
        db.session.add(site)
        db.session.flush()
        
        workflow = Workflow(
            workflow_code='WF-TEST-001',
            name='Test Workflow',
            site_id=site.id,
            status='pending',
            priority='Medium'
        )
        
        db.session.add(workflow)
        db.session.commit()
        
        assert workflow.id is not None
        assert workflow.progress_percentage == 0.0
        
        db.drop_all()


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
