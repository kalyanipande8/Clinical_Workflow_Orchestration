#!/bin/bash

# Clinical Workflow Orchestration - Quick Start Script

echo "🏥 Clinical Workflow Orchestration Tool - Setup"
echo "================================================"
echo ""

# Check Python version
echo "Checking Python version..."
python3 --version

# Create virtual environment if it doesn't exist
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

# Activate virtual environment
echo "Activating virtual environment..."
source venv/bin/activate

# Install dependencies
echo "Installing dependencies..."
pip install -q -r requirements.txt

# Initialize database
echo "Initializing database..."
python3 << EOF
from app import app
from models import db

with app.app_context():
    db.create_all()
    print("✓ Database tables created")
EOF

# Seed database
echo "Seeding database with sample data..."
python3 << EOF
from app import app
from database.seed_data import seed_database

with app.app_context():
    seed_database()
EOF

echo ""
echo "✅ Setup complete!"
echo ""
echo "To start the application:"
echo "  1. source venv/bin/activate"
echo "  2. python3 app.py"
echo ""
echo "Then open: http://localhost:5000"
echo "Login: admin / admin123"
echo ""
