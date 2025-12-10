/**
 * Clinical Workflow Orchestration - Main Application JavaScript
 */

// API Configuration
const API_BASE_URL = window.location.origin + '/api';
let authToken = localStorage.getItem('authToken');
let currentUser = null;

// ============================================================================
// AUTHENTICATION
// ============================================================================

// Login Form Handler
document.getElementById('login-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    
    const username = document.getElementById('username').value;
    const password = document.getElementById('password').value;
    const errorDiv = document.getElementById('login-error');
    
    try {
        const response = await fetch(`${API_BASE_URL}/auth/login`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ username, password })
        });
        
        const data = await response.json();
        
        if (response.ok) {
            authToken = data.access_token;
            currentUser = data.user;
            localStorage.setItem('authToken', authToken);
            localStorage.setItem('currentUser', JSON.stringify(currentUser));
            
            // Show app screen
            document.getElementById('login-screen').classList.remove('active');
            document.getElementById('app-screen').classList.add('active');
            
            // Initialize app
            initializeApp();
        } else {
            errorDiv.textContent = data.error || 'Login failed';
            errorDiv.style.display = 'block';
        }
    } catch (error) {
        console.error('Login error:', error);
        errorDiv.textContent = 'Connection error. Please try again.';
        errorDiv.style.display = 'block';
    }
});

// Logout Handler
document.getElementById('logout-btn')?.addEventListener('click', () => {
    localStorage.removeItem('authToken');
    localStorage.removeItem('currentUser');
    authToken = null;
    currentUser = null;
    
    document.getElementById('app-screen').classList.remove('active');
    document.getElementById('login-screen').classList.add('active');
    
    // Clear form
    document.getElementById('login-form').reset();
});

// Check if already logged in
if (authToken) {
    currentUser = JSON.parse(localStorage.getItem('currentUser'));
    document.getElementById('login-screen').classList.remove('active');
    document.getElementById('app-screen').classList.add('active');
    initializeApp();
}

// ============================================================================
// APP INITIALIZATION
// ============================================================================

function initializeApp() {
    // Set user info
    if (currentUser) {
        document.getElementById('user-name').textContent = currentUser.full_name || currentUser.username;
        document.getElementById('user-role').textContent = currentUser.role.charAt(0).toUpperCase() + currentUser.role.slice(1);
        document.getElementById('user-avatar').textContent = (currentUser.full_name || currentUser.username).charAt(0).toUpperCase();
    }
    
    // Setup navigation
    setupNavigation();
    
    // Load dashboard
    loadDashboard();
}

// ============================================================================
// NAVIGATION
// ============================================================================

function setupNavigation() {
    const navItems = document.querySelectorAll('.nav-item');
    
    navItems.forEach(item => {
        item.addEventListener('click', () => {
            const viewName = item.getAttribute('data-view');
            
            // Update active nav item
            navItems.forEach(nav => nav.classList.remove('active'));
            item.classList.add('active');
            
            // Show corresponding view
            const views = document.querySelectorAll('.view');
            views.forEach(view => view.classList.remove('active'));
            document.getElementById(`${viewName}-view`).classList.add('active');
            
            // Load view data
            loadViewData(viewName);
        });
    });
}

function loadViewData(viewName) {
    switch(viewName) {
        case 'dashboard':
            loadDashboard();
            break;
        case 'workflows':
            loadWorkflows();
            break;
        case 'tasks':
            loadTasks();
            break;
        case 'sites':
            loadSites();
            break;
        case 'analytics':
            loadAnalytics();
            break;
        case 'bottlenecks':
            loadBottlenecks();
            break;
    }
}

// ============================================================================
// API HELPER FUNCTIONS
// ============================================================================

async function apiRequest(endpoint, options = {}) {
    const defaultOptions = {
        headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${authToken}`
        }
    };
    
    const response = await fetch(`${API_BASE_URL}${endpoint}`, {
        ...defaultOptions,
        ...options,
        headers: {
            ...defaultOptions.headers,
            ...options.headers
        }
    });
    
    if (!response.ok) {
        throw new Error(`API request failed: ${response.statusText}`);
    }
    
    return response.json();
}

// ============================================================================
// DASHBOARD
// ============================================================================

async function loadDashboard() {
    try {
        // Load dashboard metrics
        const summary = await apiRequest('/analytics/dashboard');
        
        // Update metrics
        document.getElementById('metric-active-workflows').textContent = summary.active_workflows || 0;
        document.getElementById('metric-pending-tasks').textContent = summary.pending_tasks || 0;
        document.getElementById('metric-overdue-tasks').textContent = summary.overdue_tasks || 0;
        document.getElementById('metric-completed-week').textContent = summary.completed_this_week || 0;
        document.getElementById('metric-time-saved').textContent = `${Math.round(summary.time_saved_this_week_hours || 0)}h`;
        document.getElementById('metric-auto-assign').textContent = `${Math.round(summary.auto_assignment_rate || 0)}%`;
        
        // Load recent workflows
        const workflows = await apiRequest('/workflows?limit=5');
        displayRecentWorkflows(workflows.slice(0, 5));
        
        // Load user's tasks
        if (currentUser) {
            const tasks = await apiRequest(`/tasks?assignee_id=${currentUser.id}&limit=5`);
            displayMyTasks(tasks.slice(0, 5));
        }
    } catch (error) {
        console.error('Error loading dashboard:', error);
    }
}

function displayRecentWorkflows(workflows) {
    const container = document.getElementById('recent-workflows');
    
    if (!workflows || workflows.length === 0) {
        container.innerHTML = '<div class="loading">No workflows found</div>';
        return;
    }
    
    container.innerHTML = workflows.map(workflow => `
        <div class="list-item">
            <div style="display: flex; justify-content: space-between; align-items: start; margin-bottom: 0.5rem;">
                <div>
                    <div style="font-weight: 600; margin-bottom: 0.25rem;">${workflow.name}</div>
                    <div style="font-size: 0.875rem; color: var(--text-secondary);">${workflow.site_name || 'N/A'}</div>
                </div>
                <span class="status-badge status-${workflow.status.replace('_', '-')}">${workflow.status}</span>
            </div>
            <div style="display: flex; gap: 1rem; font-size: 0.875rem; color: var(--text-tertiary);">
                <span>📊 ${workflow.progress_percentage}% complete</span>
                <span class="priority-${workflow.priority.toLowerCase()}">⚡ ${workflow.priority}</span>
            </div>
        </div>
    `).join('');
}

function displayMyTasks(tasks) {
    const container = document.getElementById('my-tasks');
    
    if (!tasks || tasks.length === 0) {
        container.innerHTML = '<div class="loading">No tasks assigned</div>';
        return;
    }
    
    container.innerHTML = tasks.map(task => `
        <div class="list-item">
            <div style="display: flex; justify-content: space-between; align-items: start; margin-bottom: 0.5rem;">
                <div>
                    <div style="font-weight: 600; margin-bottom: 0.25rem;">${task.title}</div>
                    <div style="font-size: 0.875rem; color: var(--text-secondary);">${task.workflow_name || 'N/A'}</div>
                </div>
                <span class="status-badge status-${task.status.replace('_', '-')}">${task.status}</span>
            </div>
            <div style="display: flex; gap: 1rem; font-size: 0.875rem; color: var(--text-tertiary);">
                ${task.due_date ? `<span>📅 Due: ${new Date(task.due_date).toLocaleDateString()}</span>` : ''}
                <span class="priority-${task.priority.toLowerCase()}">⚡ ${task.priority}</span>
            </div>
        </div>
    `).join('');
}

// ============================================================================
// WORKFLOWS VIEW
// ============================================================================

async function loadWorkflows() {
    try {
        const workflows = await apiRequest('/workflows');
        displayWorkflows(workflows);
    } catch (error) {
        console.error('Error loading workflows:', error);
        document.getElementById('workflows-list').innerHTML = '<div class="loading">Error loading workflows</div>';
    }
}

function displayWorkflows(workflows) {
    const container = document.getElementById('workflows-list');
    
    if (!workflows || workflows.length === 0) {
        container.innerHTML = '<div class="loading">No workflows found</div>';
        return;
    }
    
    container.innerHTML = `
        <div style="display: grid; gap: 1rem;">
            ${workflows.map(workflow => `
                <div class="list-item">
                    <div style="display: grid; grid-template-columns: 2fr 1fr 1fr 1fr 1fr; gap: 1rem; align-items: center;">
                        <div>
                            <div style="font-weight: 600; margin-bottom: 0.25rem;">${workflow.name}</div>
                            <div style="font-size: 0.875rem; color: var(--text-secondary);">${workflow.workflow_code}</div>
                        </div>
                        <div>
                            <div style="font-size: 0.75rem; color: var(--text-tertiary); margin-bottom: 0.25rem;">Site</div>
                            <div style="font-size: 0.875rem;">${workflow.site_name || 'N/A'}</div>
                        </div>
                        <div>
                            <div style="font-size: 0.75rem; color: var(--text-tertiary); margin-bottom: 0.25rem;">Progress</div>
                            <div style="font-size: 0.875rem;">${workflow.progress_percentage}%</div>
                        </div>
                        <div>
                            <span class="status-badge status-${workflow.status.replace('_', '-')}">${workflow.status}</span>
                        </div>
                        <div>
                            <span class="priority-${workflow.priority.toLowerCase()}" style="font-weight: 600;">${workflow.priority}</span>
                        </div>
                    </div>
                </div>
            `).join('')}
        </div>
    `;
}

// ============================================================================
// TASKS VIEW
// ============================================================================

async function loadTasks() {
    try {
        const tasks = await apiRequest('/tasks');
        displayTasksList(tasks);
    } catch (error) {
        console.error('Error loading tasks:', error);
        document.getElementById('tasks-list').innerHTML = '<div class="loading">Error loading tasks</div>';
    }
}

function displayTasksList(tasks) {
    const container = document.getElementById('tasks-list');
    
    if (!tasks || tasks.length === 0) {
        container.innerHTML = '<div class="loading">No tasks found</div>';
        return;
    }
    
    container.innerHTML = `
        <div style="display: grid; gap: 1rem;">
            ${tasks.map(task => `
                <div class="list-item">
                    <div style="display: grid; grid-template-columns: 2fr 1fr 1fr 1fr 1fr; gap: 1rem; align-items: center;">
                        <div>
                            <div style="font-weight: 600; margin-bottom: 0.25rem;">${task.title}</div>
                            <div style="font-size: 0.875rem; color: var(--text-secondary);">${task.workflow_name || 'N/A'}</div>
                        </div>
                        <div>
                            <div style="font-size: 0.75rem; color: var(--text-tertiary); margin-bottom: 0.25rem;">Assignee</div>
                            <div style="font-size: 0.875rem;">${task.assignee_name || 'Unassigned'}</div>
                        </div>
                        <div>
                            <div style="font-size: 0.75rem; color: var(--text-tertiary); margin-bottom: 0.25rem;">Due Date</div>
                            <div style="font-size: 0.875rem;">${task.due_date ? new Date(task.due_date).toLocaleDateString() : 'N/A'}</div>
                        </div>
                        <div>
                            <span class="status-badge status-${task.status.replace('_', '-')}">${task.status}</span>
                        </div>
                        <div>
                            <span class="priority-${task.priority.toLowerCase()}" style="font-weight: 600;">${task.priority}</span>
                        </div>
                    </div>
                </div>
            `).join('')}
        </div>
    `;
}

// ============================================================================
// SITES VIEW
// ============================================================================

async function loadSites() {
    try {
        const sites = await apiRequest('/sites');
        displaySites(sites);
    } catch (error) {
        console.error('Error loading sites:', error);
        document.getElementById('sites-list').innerHTML = '<div class="loading">Error loading sites</div>';
    }
}

function displaySites(sites) {
    const container = document.getElementById('sites-list');
    
    if (!sites || sites.length === 0) {
        container.innerHTML = '<div class="loading">No sites found</div>';
        return;
    }
    
    container.innerHTML = `
        <div style="display: grid; gap: 1rem;">
            ${sites.map(site => `
                <div class="list-item">
                    <div style="display: grid; grid-template-columns: 2fr 1fr 1fr 1fr 1fr; gap: 1rem; align-items: center;">
                        <div>
                            <div style="font-weight: 600; margin-bottom: 0.25rem;">${site.name}</div>
                            <div style="font-size: 0.875rem; color: var(--text-secondary);">${site.site_code}</div>
                        </div>
                        <div>
                            <div style="font-size: 0.75rem; color: var(--text-tertiary); margin-bottom: 0.25rem;">Location</div>
                            <div style="font-size: 0.875rem;">${site.city || 'N/A'}, ${site.state || 'N/A'}</div>
                        </div>
                        <div>
                            <div style="font-size: 0.75rem; color: var(--text-tertiary); margin-bottom: 0.25rem;">Type</div>
                            <div style="font-size: 0.875rem;">${site.site_type || 'N/A'}</div>
                        </div>
                        <div>
                            <div style="font-size: 0.75rem; color: var(--text-tertiary); margin-bottom: 0.25rem;">Workflows</div>
                            <div style="font-size: 0.875rem;">${site.total_workflows || 0}</div>
                        </div>
                        <div>
                            <div style="font-size: 0.75rem; color: var(--text-tertiary); margin-bottom: 0.25rem;">Completion Rate</div>
                            <div style="font-size: 0.875rem; font-weight: 600; color: var(--success);">${site.completion_rate || 0}%</div>
                        </div>
                    </div>
                </div>
            `).join('')}
        </div>
    `;
}

// ============================================================================
// ANALYTICS VIEW
// ============================================================================

async function loadAnalytics() {
    try {
        const impact = await apiRequest('/analytics/automation-impact?days=30');
        displayAutomationImpact(impact);
    } catch (error) {
        console.error('Error loading analytics:', error);
        document.getElementById('automation-impact').innerHTML = '<div class="loading">Error loading analytics</div>';
    }
}

function displayAutomationImpact(impact) {
    const container = document.getElementById('automation-impact');
    
    container.innerHTML = `
        <div style="display: grid; gap: 1.5rem;">
            <div class="metric-card">
                <div class="metric-icon" style="background: var(--primary-gradient);">📊</div>
                <div class="metric-content">
                    <div class="metric-label">Total Tasks (Last 30 Days)</div>
                    <div class="metric-value">${impact.total_tasks || 0}</div>
                </div>
            </div>
            
            <div class="metric-card highlight">
                <div class="metric-icon" style="background: var(--success-gradient);">🤖</div>
                <div class="metric-content">
                    <div class="metric-label">Auto-Assigned Tasks</div>
                    <div class="metric-value">${impact.auto_assigned_tasks || 0}</div>
                    <div class="metric-sublabel">${impact.auto_assignment_rate || 0}% of all tasks</div>
                </div>
            </div>
            
            <div class="metric-card highlight">
                <div class="metric-icon" style="background: var(--warning-gradient);">⚡</div>
                <div class="metric-content">
                    <div class="metric-label">Time Saved</div>
                    <div class="metric-value">${Math.round(impact.time_saved_hours || 0)}h</div>
                    <div class="metric-sublabel">Through automation</div>
                </div>
            </div>
            
            <div class="metric-card highlight">
                <div class="metric-icon" style="background: var(--secondary-gradient);">📈</div>
                <div class="metric-content">
                    <div class="metric-label">Manual Effort Reduction</div>
                    <div class="metric-value">${impact.effort_reduction_percentage || 0}%</div>
                    <div class="metric-sublabel">Compared to manual processes</div>
                </div>
            </div>
        </div>
    `;
}

// ============================================================================
// BOTTLENECKS VIEW
// ============================================================================

async function loadBottlenecks() {
    try {
        // Get all active workflows and check for bottlenecks
        const workflows = await apiRequest('/workflows?status=in_progress');
        
        let allBottlenecks = [];
        for (const workflow of workflows.slice(0, 10)) { // Check first 10 workflows
            try {
                const bottlenecks = await apiRequest(`/analytics/bottlenecks?workflow_id=${workflow.id}`);
                allBottlenecks = allBottlenecks.concat(bottlenecks);
            } catch (error) {
                console.error(`Error loading bottlenecks for workflow ${workflow.id}:`, error);
            }
        }
        
        displayBottlenecks(allBottlenecks);
    } catch (error) {
        console.error('Error loading bottlenecks:', error);
        document.getElementById('bottlenecks-list').innerHTML = '<div class="loading">Error loading bottlenecks</div>';
    }
}

function displayBottlenecks(bottlenecks) {
    const container = document.getElementById('bottlenecks-list');
    
    if (!bottlenecks || bottlenecks.length === 0) {
        container.innerHTML = '<div class="loading">✅ No bottlenecks detected! All workflows running smoothly.</div>';
        return;
    }
    
    container.innerHTML = bottlenecks.map(bottleneck => `
        <div class="list-item" style="border-left: 4px solid ${getSeverityColor(bottleneck.severity)};">
            <div style="display: flex; justify-content: space-between; align-items: start; margin-bottom: 0.75rem;">
                <div>
                    <div style="font-weight: 600; margin-bottom: 0.25rem;">${bottleneck.issue}</div>
                    <div style="font-size: 0.875rem; color: var(--text-secondary);">${bottleneck.workflow_name || 'N/A'}</div>
                </div>
                <span class="status-badge" style="background: ${getSeverityColor(bottleneck.severity)}20; color: ${getSeverityColor(bottleneck.severity)};">
                    ${bottleneck.severity.toUpperCase()}
                </span>
            </div>
            ${bottleneck.task ? `
                <div style="font-size: 0.875rem; color: var(--text-secondary); margin-bottom: 0.5rem;">
                    Task: ${bottleneck.task.title}
                </div>
            ` : ''}
            <div style="font-size: 0.875rem; color: var(--text-tertiary); padding: 0.75rem; background: rgba(255,255,255,0.03); border-radius: 8px;">
                💡 ${bottleneck.recommendation}
            </div>
        </div>
    `).join('');
}

function getSeverityColor(severity) {
    const colors = {
        'critical': '#ff6b6b',
        'high': '#fa709a',
        'medium': '#fee140',
        'low': '#4facfe'
    };
    return colors[severity] || colors.medium;
}

// ============================================================================
// AUTO-REFRESH
// ============================================================================

// Refresh dashboard every 30 seconds
setInterval(() => {
    const dashboardView = document.getElementById('dashboard-view');
    if (dashboardView && dashboardView.classList.contains('active')) {
        loadDashboard();
    }
}, 30000);
