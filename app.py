"""
Falak Auto Works - Estimation & Billing System V2
A mobile-first, mechanic-friendly web application for managing repair estimates.
"""

from flask import Flask, render_template, request, jsonify, redirect, url_for, send_file
from datetime import datetime
import sqlite3
import os
import io
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm, cm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT

app = Flask(__name__)
app.secret_key = 'falak_auto_works_2024'

DATABASE = 'car_repair.db'

# ============== DATABASE HELPERS ==============

def get_db():
    """Get database connection with row factory."""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initialize database with schema and sample data."""
    conn = get_db()
    cursor = conn.cursor()
    
    # Create tables
    cursor.executescript('''
        -- Car Companies (Worldwide)
        CREATE TABLE IF NOT EXISTS car_companies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            country TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        
        -- Car Models
        CREATE TABLE IF NOT EXISTS car_models (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (company_id) REFERENCES car_companies(id),
            UNIQUE(company_id, name)
        );
        
        -- Car Variants
        CREATE TABLE IF NOT EXISTS car_variants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            model_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            year_from INTEGER,
            year_to INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (model_id) REFERENCES car_models(id),
            UNIQUE(model_id, name)
        );
        
        -- Parts Master
        CREATE TABLE IF NOT EXISTS parts_master (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            part_name TEXT NOT NULL UNIQUE,
            part_code TEXT,
            default_price REAL DEFAULT 0,
            category TEXT DEFAULT 'General',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        
        -- Service Charges Master
        CREATE TABLE IF NOT EXISTS services_master (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            default_price REAL NOT NULL,
            category TEXT DEFAULT 'Labor',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        
        -- Estimates (main table with new fields)
        CREATE TABLE IF NOT EXISTS estimates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            estimate_number TEXT UNIQUE NOT NULL,
            customer_name TEXT NOT NULL,
            customer_phone TEXT,
            customer_address TEXT,
            vehicle_number TEXT NOT NULL,
            fuel_type TEXT DEFAULT 'Petrol',
            odometer_reading INTEGER DEFAULT 0,
            company_name TEXT,
            model_name TEXT,
            variant_name TEXT,
            manufacturing_year INTEGER,
            fuel_level TEXT DEFAULT 'Half',
            bill_type TEXT DEFAULT 'parts_service',
            total_parts_amount REAL DEFAULT 0,
            total_service_amount REAL DEFAULT 0,
            grand_total REAL DEFAULT 0,
            notes TEXT,
            status TEXT DEFAULT 'active',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        
        -- Estimate Items (parts in estimate)
        CREATE TABLE IF NOT EXISTS estimate_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            estimate_id INTEGER NOT NULL,
            part_name TEXT NOT NULL,
            part_code TEXT,
            quantity INTEGER DEFAULT 1,
            unit_price REAL NOT NULL,
            total_price REAL NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (estimate_id) REFERENCES estimates(id)
        );
        
        -- Estimate Services
        CREATE TABLE IF NOT EXISTS estimate_services (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            estimate_id INTEGER NOT NULL,
            service_name TEXT NOT NULL,
            price REAL NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (estimate_id) REFERENCES estimates(id)
        );
        
        -- Shop Settings
        CREATE TABLE IF NOT EXISTS shop_settings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            shop_name TEXT DEFAULT 'Falak Auto Works',
            owner_name TEXT,
            shop_address TEXT,
            shop_phone TEXT,
            shop_email TEXT,
            gst_number TEXT,
            logo_path TEXT,
            footer_text TEXT DEFAULT 'Thank you for choosing our services!',
            bank_name TEXT,
            account_name TEXT,
            account_number TEXT,
            ifsc_code TEXT,
            upi_id TEXT,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        
        -- Final Bills
        CREATE TABLE IF NOT EXISTS final_bills (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bill_number TEXT UNIQUE NOT NULL,
            estimate_id INTEGER NOT NULL,
            customer_name TEXT,
            customer_phone TEXT,
            customer_address TEXT,
            vehicle_number TEXT,
            company_name TEXT,
            model_name TEXT,
            variant_name TEXT,
            original_parts_total REAL DEFAULT 0,
            original_service_total REAL DEFAULT 0,
            removed_parts_total REAL DEFAULT 0,
            removed_service_total REAL DEFAULT 0,
            additional_parts_total REAL DEFAULT 0,
            additional_service_total REAL DEFAULT 0,
            final_total REAL DEFAULT 0,
            notes TEXT,
            status TEXT DEFAULT 'active',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (estimate_id) REFERENCES estimates(id)
        );
        
        -- Final Bill Items
        CREATE TABLE IF NOT EXISTS final_bill_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bill_id INTEGER NOT NULL,
            part_name TEXT NOT NULL,
            part_code TEXT,
            quantity INTEGER DEFAULT 1,
            unit_price REAL NOT NULL,
            total_price REAL NOT NULL,
            item_type TEXT DEFAULT 'original',
            is_removed INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (bill_id) REFERENCES final_bills(id)
        );
        
        -- Final Bill Services
        CREATE TABLE IF NOT EXISTS final_bill_services (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bill_id INTEGER NOT NULL,
            service_name TEXT NOT NULL,
            price REAL NOT NULL,
            service_type TEXT DEFAULT 'original',
            is_removed INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (bill_id) REFERENCES final_bills(id)
        );
    ''')
    
    # Insert default shop settings if not exists
    cursor.execute("SELECT COUNT(*) FROM shop_settings")
    if cursor.fetchone()[0] == 0:
        cursor.execute('''
            INSERT INTO shop_settings (shop_name, shop_address, shop_phone, shop_email)
            VALUES (?, ?, ?, ?)
        ''', ('Falak Auto Works', 'Main Road, Industrial Area', '+91 98765 43210', 'falak@autoworks.com'))
    
    # Check if we need to insert sample data
    cursor.execute("SELECT COUNT(*) FROM car_companies")
    if cursor.fetchone()[0] == 0:
        insert_sample_data(cursor)
    
    conn.commit()
    conn.close()

def insert_sample_data(cursor):
    """Insert comprehensive worldwide car data and parts/services."""
    
    # Worldwide Car Manufacturers
    companies = [
        # Indian
        ('Maruti Suzuki', 'India'),
        ('Tata Motors', 'India'),
        ('Mahindra', 'India'),
        # Japanese
        ('Toyota', 'Japan'),
        ('Honda', 'Japan'),
        ('Nissan', 'Japan'),
        ('Suzuki', 'Japan'),
        ('Mazda', 'Japan'),
        ('Mitsubishi', 'Japan'),
        ('Subaru', 'Japan'),
        # Korean
        ('Hyundai', 'South Korea'),
        ('Kia', 'South Korea'),
        # German
        ('Volkswagen', 'Germany'),
        ('BMW', 'Germany'),
        ('Mercedes-Benz', 'Germany'),
        ('Audi', 'Germany'),
        ('Porsche', 'Germany'),
        # American
        ('Ford', 'USA'),
        ('Chevrolet', 'USA'),
        ('Jeep', 'USA'),
        ('Tesla', 'USA'),
        ('GMC', 'USA'),
        # French
        ('Renault', 'France'),
        ('Peugeot', 'France'),
        ('Citroen', 'France'),
        # Italian
        ('Fiat', 'Italy'),
        ('Alfa Romeo', 'Italy'),
        # British
        ('Land Rover', 'UK'),
        ('Jaguar', 'UK'),
        ('Mini', 'UK'),
        # Chinese
        ('MG Motor', 'China'),
        ('BYD', 'China'),
        # Swedish
        ('Volvo', 'Sweden'),
        # Czech
        ('Skoda', 'Czech Republic'),
    ]
    
    for company, country in companies:
        cursor.execute("INSERT OR IGNORE INTO car_companies (name, country) VALUES (?, ?)", (company, country))
    
    # Models for each company
    models_data = {
        'Maruti Suzuki': ['Swift', 'Baleno', 'Dzire', 'Vitara Brezza', 'Alto', 'WagonR', 'Ertiga', 'Ciaz', 'S-Presso', 'Celerio', 'Ignis', 'XL6', 'Grand Vitara', 'Fronx', 'Jimny', 'Invicto'],
        'Tata Motors': ['Nexon', 'Punch', 'Harrier', 'Safari', 'Altroz', 'Tiago', 'Tigor', 'Nano', 'Hexa', 'Bolt', 'Zest', 'Curvv'],
        'Mahindra': ['Thar', 'XUV700', 'Scorpio', 'XUV300', 'Bolero', 'XUV400', 'Scorpio-N', 'XUV3XO', 'Marazzo', 'KUV100'],
        'Toyota': ['Innova Crysta', 'Fortuner', 'Glanza', 'Urban Cruiser', 'Camry', 'Yaris', 'Corolla', 'Land Cruiser', 'Hilux', 'Vellfire', 'Innova Hycross', 'Rumion'],
        'Honda': ['City', 'Amaze', 'Elevate', 'WR-V', 'Jazz', 'Civic', 'CR-V', 'BR-V', 'Accord'],
        'Nissan': ['Magnite', 'Kicks', 'GT-R', 'X-Trail', 'Terrano', 'Sunny'],
        'Suzuki': ['Jimny', 'S-Cross', 'Vitara', 'Swift Sport', 'Ignis'],
        'Mazda': ['CX-5', 'MX-5', 'Mazda3', 'Mazda6', 'CX-30', 'CX-9'],
        'Mitsubishi': ['Outlander', 'Pajero', 'Eclipse Cross', 'ASX', 'Triton'],
        'Subaru': ['Outback', 'Forester', 'Impreza', 'WRX', 'XV', 'BRZ', 'Legacy'],
        'Hyundai': ['i20', 'Creta', 'Venue', 'Verna', 'Grand i10', 'Tucson', 'Alcazar', 'Santro', 'Aura', 'Exter', 'Ioniq 5', 'Kona'],
        'Kia': ['Seltos', 'Sonet', 'Carens', 'EV6', 'Carnival', 'Sportage', 'Stonic'],
        'Volkswagen': ['Polo', 'Vento', 'Taigun', 'Tiguan', 'Virtus', 'Golf', 'Passat', 'Jetta', 'Beetle'],
        'BMW': ['3 Series', '5 Series', '7 Series', 'X1', 'X3', 'X5', 'X7', 'M3', 'M5', 'i4', 'iX'],
        'Mercedes-Benz': ['A-Class', 'C-Class', 'E-Class', 'S-Class', 'GLA', 'GLC', 'GLE', 'GLS', 'AMG GT', 'EQC', 'EQS'],
        'Audi': ['A3', 'A4', 'A6', 'A8', 'Q3', 'Q5', 'Q7', 'Q8', 'e-tron', 'RS5', 'RS7'],
        'Porsche': ['Cayenne', 'Macan', 'Panamera', '911', 'Taycan', 'Boxster', 'Cayman'],
        'Ford': ['EcoSport', 'Endeavour', 'Figo', 'Aspire', 'Freestyle', 'Mustang', 'F-150', 'Ranger', 'Bronco'],
        'Chevrolet': ['Beat', 'Spark', 'Cruze', 'Trailblazer', 'Captiva', 'Tavera', 'Camaro', 'Corvette'],
        'Jeep': ['Compass', 'Meridian', 'Wrangler', 'Grand Cherokee', 'Renegade'],
        'Tesla': ['Model 3', 'Model Y', 'Model S', 'Model X', 'Cybertruck'],
        'GMC': ['Sierra', 'Yukon', 'Acadia', 'Terrain', 'Canyon'],
        'Renault': ['Kwid', 'Triber', 'Kiger', 'Duster', 'Captur', 'Megane', 'Clio'],
        'Peugeot': ['208', '308', '3008', '5008', '508', '2008'],
        'Citroen': ['C3', 'C5 Aircross', 'C3 Aircross', 'Berlingo'],
        'Fiat': ['Punto', 'Linea', '500', 'Panda', 'Tipo'],
        'Alfa Romeo': ['Giulia', 'Stelvio', 'Giulietta', 'Tonale'],
        'Land Rover': ['Defender', 'Discovery', 'Range Rover', 'Range Rover Sport', 'Range Rover Evoque', 'Range Rover Velar'],
        'Jaguar': ['XE', 'XF', 'F-Pace', 'E-Pace', 'I-Pace', 'F-Type'],
        'Mini': ['Cooper', 'Countryman', 'Clubman', 'Convertible'],
        'MG Motor': ['Hector', 'Astor', 'Gloster', 'ZS EV', 'Comet', 'Hector Plus'],
        'BYD': ['Atto 3', 'Seal', 'Han', 'Tang', 'Dolphin'],
        'Volvo': ['XC40', 'XC60', 'XC90', 'S60', 'S90', 'V60', 'C40'],
        'Skoda': ['Kushaq', 'Slavia', 'Octavia', 'Superb', 'Kodiaq', 'Karoq', 'Rapid'],
    }
    
    for company, models in models_data.items():
        cursor.execute("SELECT id FROM car_companies WHERE name = ?", (company,))
        result = cursor.fetchone()
        if result:
            company_id = result[0]
            for model in models:
                cursor.execute("INSERT OR IGNORE INTO car_models (company_id, name) VALUES (?, ?)", (company_id, model))
    
    # Common Variants
    common_variants = ['Base', 'Standard', 'Mid', 'Top', 'Premium', 'Luxury', 'Sport', 'GT', 'Limited Edition', 'Anniversary Edition']
    indian_variants = ['LXI', 'VXI', 'ZXI', 'ZXI+', 'Sigma', 'Delta', 'Zeta', 'Alpha', 'XE', 'XM', 'XZ', 'XZ+', 'XZA+', 'E', 'EX', 'S', 'SX', 'SX(O)', 'Magna', 'Sportz', 'Asta', 'Asta(O)', 'V', 'VX', 'ZX', 'HTE', 'HTK', 'HTK+', 'HTX', 'GTX', 'GTX+', 'Active', 'Ambition', 'Style', 'Monte Carlo', 'L&K']
    
    cursor.execute("SELECT id FROM car_models")
    all_models = cursor.fetchall()
    
    for model in all_models:
        model_id = model[0]
        # Add random selection of variants
        for variant in indian_variants[:8]:  # Add first 8 variants to each model
            cursor.execute(
                "INSERT OR IGNORE INTO car_variants (model_id, name, year_from, year_to) VALUES (?, ?, ?, ?)",
                (model_id, variant, 2018, 2025)
            )
    
    # Universal Parts List
    parts_list = [
        # Body Parts
        ('Front Bumper', 'BP-001', 8500, 'Body Parts'),
        ('Rear Bumper', 'BP-002', 7500, 'Body Parts'),
        ('Front Fender Left', 'BP-003', 5500, 'Body Parts'),
        ('Front Fender Right', 'BP-004', 5500, 'Body Parts'),
        ('Rear Fender Left', 'BP-005', 4500, 'Body Parts'),
        ('Rear Fender Right', 'BP-006', 4500, 'Body Parts'),
        ('Hood/Bonnet', 'BP-007', 12000, 'Body Parts'),
        ('Trunk Lid/Dicky', 'BP-008', 9500, 'Body Parts'),
        ('Front Door Left', 'BP-009', 15000, 'Body Parts'),
        ('Front Door Right', 'BP-010', 15000, 'Body Parts'),
        ('Rear Door Left', 'BP-011', 13000, 'Body Parts'),
        ('Rear Door Right', 'BP-012', 13000, 'Body Parts'),
        ('Roof Panel', 'BP-013', 18000, 'Body Parts'),
        ('Quarter Panel Left', 'BP-014', 8000, 'Body Parts'),
        ('Quarter Panel Right', 'BP-015', 8000, 'Body Parts'),
        ('Rocker Panel Left', 'BP-016', 4000, 'Body Parts'),
        ('Rocker Panel Right', 'BP-017', 4000, 'Body Parts'),
        ('A Pillar Left', 'BP-018', 6000, 'Body Parts'),
        ('A Pillar Right', 'BP-019', 6000, 'Body Parts'),
        ('B Pillar Left', 'BP-020', 5500, 'Body Parts'),
        ('B Pillar Right', 'BP-021', 5500, 'Body Parts'),
        ('C Pillar Left', 'BP-022', 5000, 'Body Parts'),
        ('C Pillar Right', 'BP-023', 5000, 'Body Parts'),
        
        # Lights
        ('Headlight Assembly Left', 'LT-001', 12000, 'Lights'),
        ('Headlight Assembly Right', 'LT-002', 12000, 'Lights'),
        ('Tail Light Left', 'LT-003', 6500, 'Lights'),
        ('Tail Light Right', 'LT-004', 6500, 'Lights'),
        ('Fog Lamp Left', 'LT-005', 3500, 'Lights'),
        ('Fog Lamp Right', 'LT-006', 3500, 'Lights'),
        ('DRL Left', 'LT-007', 4000, 'Lights'),
        ('DRL Right', 'LT-008', 4000, 'Lights'),
        ('Side Mirror Left', 'LT-009', 4500, 'Lights'),
        ('Side Mirror Right', 'LT-010', 4500, 'Lights'),
        ('Third Brake Light', 'LT-011', 2500, 'Lights'),
        ('Reverse Light', 'LT-012', 1500, 'Lights'),
        ('Turn Signal Light', 'LT-013', 1200, 'Lights'),
        
        # Glass
        ('Windshield Front', 'GL-001', 8500, 'Glass'),
        ('Windshield Rear', 'GL-002', 6500, 'Glass'),
        ('Door Glass Front Left', 'GL-003', 3500, 'Glass'),
        ('Door Glass Front Right', 'GL-004', 3500, 'Glass'),
        ('Door Glass Rear Left', 'GL-005', 3000, 'Glass'),
        ('Door Glass Rear Right', 'GL-006', 3000, 'Glass'),
        ('Quarter Glass Left', 'GL-007', 2500, 'Glass'),
        ('Quarter Glass Right', 'GL-008', 2500, 'Glass'),
        ('Sunroof Glass', 'GL-009', 15000, 'Glass'),
        
        # Grille & Trim
        ('Front Grille', 'GT-001', 4500, 'Grille & Trim'),
        ('Bumper Grille', 'GT-002', 2500, 'Grille & Trim'),
        ('Door Handle Front Left', 'GT-003', 1200, 'Grille & Trim'),
        ('Door Handle Front Right', 'GT-004', 1200, 'Grille & Trim'),
        ('Door Handle Rear Left', 'GT-005', 1200, 'Grille & Trim'),
        ('Door Handle Rear Right', 'GT-006', 1200, 'Grille & Trim'),
        ('Door Molding', 'GT-007', 1800, 'Grille & Trim'),
        ('Wheel Arch Cladding', 'GT-008', 2200, 'Grille & Trim'),
        ('Side Skirt Left', 'GT-009', 3500, 'Grille & Trim'),
        ('Side Skirt Right', 'GT-010', 3500, 'Grille & Trim'),
        ('Rear Spoiler', 'GT-011', 6000, 'Grille & Trim'),
        
        # Mechanical
        ('Radiator', 'MC-001', 9500, 'Mechanical'),
        ('AC Condenser', 'MC-002', 7500, 'Mechanical'),
        ('Radiator Fan', 'MC-003', 4500, 'Mechanical'),
        ('Suspension Arm Front', 'MC-004', 5500, 'Mechanical'),
        ('Suspension Arm Rear', 'MC-005', 5000, 'Mechanical'),
        ('Shock Absorber Front', 'MC-006', 4000, 'Mechanical'),
        ('Shock Absorber Rear', 'MC-007', 3500, 'Mechanical'),
        ('Brake Disc Front', 'MC-008', 3500, 'Mechanical'),
        ('Brake Disc Rear', 'MC-009', 3000, 'Mechanical'),
        ('Brake Pad Set Front', 'MC-010', 2500, 'Mechanical'),
        ('Brake Pad Set Rear', 'MC-011', 2000, 'Mechanical'),
        ('Wheel Rim Alloy', 'MC-012', 6500, 'Mechanical'),
        ('Wheel Rim Steel', 'MC-013', 3500, 'Mechanical'),
        ('Tyre', 'MC-014', 5000, 'Mechanical'),
        ('Battery', 'MC-015', 8000, 'Mechanical'),
        ('Alternator', 'MC-016', 9000, 'Mechanical'),
        ('Starter Motor', 'MC-017', 7000, 'Mechanical'),
        ('Water Pump', 'MC-018', 4500, 'Mechanical'),
        ('Fuel Pump', 'MC-019', 6000, 'Mechanical'),
        ('Oil Filter', 'MC-020', 500, 'Mechanical'),
        ('Air Filter', 'MC-021', 800, 'Mechanical'),
        ('Fuel Filter', 'MC-022', 700, 'Mechanical'),
        ('Cabin Filter', 'MC-023', 600, 'Mechanical'),
        ('Clutch Kit', 'MC-024', 8500, 'Mechanical'),
        ('Flywheel', 'MC-025', 7500, 'Mechanical'),
        
        # Interior
        ('Seat Cover Set', 'IN-001', 5000, 'Interior'),
        ('Floor Mat Set', 'IN-002', 2500, 'Interior'),
        ('Dashboard', 'IN-003', 15000, 'Interior'),
        ('Steering Wheel', 'IN-004', 8000, 'Interior'),
        ('Door Panel Left', 'IN-005', 4500, 'Interior'),
        ('Door Panel Right', 'IN-006', 4500, 'Interior'),
        ('Rearview Mirror', 'IN-007', 2000, 'Interior'),
        ('Glove Box', 'IN-008', 3000, 'Interior'),
        ('Center Console', 'IN-009', 5500, 'Interior'),
        ('Armrest', 'IN-010', 2500, 'Interior'),
        
        # Electrical
        ('ECU Module', 'EL-001', 25000, 'Electrical'),
        ('Ignition Coil', 'EL-002', 3500, 'Electrical'),
        ('Spark Plug Set', 'EL-003', 1500, 'Electrical'),
        ('Oxygen Sensor', 'EL-004', 4000, 'Electrical'),
        ('ABS Sensor', 'EL-005', 3500, 'Electrical'),
        ('Speed Sensor', 'EL-006', 2500, 'Electrical'),
        ('Parking Sensor', 'EL-007', 2000, 'Electrical'),
        ('Reverse Camera', 'EL-008', 3500, 'Electrical'),
        ('Music System', 'EL-009', 8000, 'Electrical'),
        ('Speakers Set', 'EL-010', 4500, 'Electrical'),
        ('Wiring Harness', 'EL-011', 12000, 'Electrical'),
    ]
    
    for part in parts_list:
        cursor.execute('''
            INSERT OR IGNORE INTO parts_master (part_name, part_code, default_price, category)
            VALUES (?, ?, ?, ?)
        ''', part)
    
    # Services Master
    services = [
        # Labor
        ('Denting Minor', 1500, 'Labor'),
        ('Denting Major', 3500, 'Labor'),
        ('Denting Full Panel', 5000, 'Labor'),
        ('Painting Per Panel', 4000, 'Labor'),
        ('Painting Full Body', 35000, 'Labor'),
        ('Painting Touch Up', 1500, 'Labor'),
        ('Polishing Full Body', 3500, 'Labor'),
        ('Polishing Per Panel', 800, 'Labor'),
        ('Welding Work', 2000, 'Labor'),
        ('Panel Alignment', 2500, 'Labor'),
        ('Bumper Repair Minor', 1200, 'Labor'),
        ('Bumper Repair Major', 2500, 'Labor'),
        ('Glass Fitting', 800, 'Labor'),
        ('Electrical Repair', 1500, 'Labor'),
        ('AC Repair', 2500, 'Labor'),
        ('AC Gas Refill', 1500, 'Labor'),
        ('Wheel Alignment', 800, 'Labor'),
        ('Wheel Balancing', 500, 'Labor'),
        ('Brake Service', 1200, 'Labor'),
        ('Suspension Work', 2000, 'Labor'),
        ('Engine Tuning', 2500, 'Labor'),
        ('Oil Change', 500, 'Labor'),
        ('General Service', 2500, 'Labor'),
        ('Full Service', 5000, 'Labor'),
        
        # Miscellaneous
        ('Towing Charges', 2000, 'Miscellaneous'),
        ('Documentation', 300, 'Miscellaneous'),
        ('Insurance Claim Assistance', 1000, 'Miscellaneous'),
        ('Inspection Charges', 500, 'Miscellaneous'),
        ('Storage Charges Per Day', 200, 'Miscellaneous'),
        ('Parts Sourcing Fee', 500, 'Miscellaneous'),
        ('Express Service', 1000, 'Miscellaneous'),
        ('Pickup & Delivery', 800, 'Miscellaneous'),
    ]
    
    for service in services:
        cursor.execute('''
            INSERT OR IGNORE INTO services_master (name, default_price, category)
            VALUES (?, ?, ?)
        ''', service)


def generate_estimate_number():
    """Generate unique estimate number: EST-YYYYMMDD-XXXX."""
    conn = get_db()
    cursor = conn.cursor()
    today = datetime.now().strftime('%Y%m%d')
    cursor.execute("SELECT COUNT(*) FROM estimates WHERE estimate_number LIKE ?", (f'EST-{today}%',))
    count = cursor.fetchone()[0] + 1
    conn.close()
    return f'EST-{today}-{count:04d}'


def generate_bill_number():
    """Generate unique bill number: INV-YYYYMMDD-XXXX."""
    conn = get_db()
    cursor = conn.cursor()
    today = datetime.now().strftime('%Y%m%d')
    cursor.execute("SELECT COUNT(*) FROM final_bills WHERE bill_number LIKE ?", (f'INV-{today}%',))
    count = cursor.fetchone()[0] + 1
    conn.close()
    return f'INV-{today}-{count:04d}'


# ============== ROUTES ==============

@app.route('/')
def index():
    """Simplified Home page with just 2 main buttons."""
    return render_template('index.html')


# ---------- API ROUTES ----------

@app.route('/api/companies')
def get_companies():
    """Get all car companies."""
    conn = get_db()
    companies = conn.execute("SELECT * FROM car_companies ORDER BY name").fetchall()
    conn.close()
    return jsonify([dict(c) for c in companies])

@app.route('/api/models/<int:company_id>')
def get_models(company_id):
    """Get models for a company."""
    conn = get_db()
    models = conn.execute(
        "SELECT * FROM car_models WHERE company_id = ? ORDER BY name",
        (company_id,)
    ).fetchall()
    conn.close()
    return jsonify([dict(m) for m in models])

@app.route('/api/variants/<int:model_id>')
def get_variants(model_id):
    """Get variants for a model."""
    conn = get_db()
    variants = conn.execute(
        "SELECT * FROM car_variants WHERE model_id = ? ORDER BY name",
        (model_id,)
    ).fetchall()
    conn.close()
    return jsonify([dict(v) for v in variants])

@app.route('/api/parts')
def get_parts():
    """Get all parts."""
    conn = get_db()
    parts = conn.execute("SELECT id, part_name as name, default_price as price, category FROM parts_master ORDER BY category, part_name").fetchall()
    conn.close()
    return jsonify([dict(p) for p in parts])

@app.route('/api/services')
def get_services():
    """Get all services."""
    conn = get_db()
    services = conn.execute("SELECT id, name, default_price as price, category FROM services_master ORDER BY category, name").fetchall()
    conn.close()
    return jsonify([dict(s) for s in services])


# ---------- ESTIMATE ROUTES ----------

@app.route('/estimate/new')
def new_estimate():
    """New estimate form - Step 1."""
    return render_template('estimate_form.html')

@app.route('/api/estimate', methods=['POST'])
def create_estimate():
    """Create a new estimate."""
    data = request.json
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        estimate_number = generate_estimate_number()
        
        # Calculate totals
        total_parts = sum(item['quantity'] * item['unit_price'] for item in data.get('items', []))
        total_services = sum(s['price'] for s in data.get('services', []))
        grand_total = total_parts + total_services
        
        # Insert estimate
        cursor.execute('''
            INSERT INTO estimates (
                estimate_number, customer_name, customer_phone, customer_address,
                vehicle_number, fuel_type, odometer_reading, company_name, model_name,
                variant_name, manufacturing_year, fuel_level, bill_type,
                total_parts_amount, total_service_amount, grand_total, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            estimate_number, data['customer_name'], data.get('customer_phone', ''),
            data.get('customer_address', ''), data['vehicle_number'],
            data.get('fuel_type', 'Petrol'), data.get('odometer_reading', 0),
            data.get('company_name', ''), data.get('model_name', ''),
            data.get('variant_name', ''), data.get('manufacturing_year', 2024),
            data.get('fuel_level', 'Half'), data.get('bill_type', 'parts_service'),
            total_parts, total_services, grand_total, data.get('notes', '')
        ))
        
        estimate_id = cursor.lastrowid
        
        # Insert estimate items
        for item in data.get('items', []):
            cursor.execute('''
                INSERT INTO estimate_items (
                    estimate_id, part_name, part_code, quantity, unit_price, total_price
                ) VALUES (?, ?, ?, ?, ?, ?)
            ''', (
                estimate_id, item['part_name'], item.get('part_code', ''),
                item['quantity'], item['unit_price'], item['quantity'] * item['unit_price']
            ))
        
        # Insert estimate services
        for service in data.get('services', []):
            cursor.execute('''
                INSERT INTO estimate_services (
                    estimate_id, service_name, price
                ) VALUES (?, ?, ?)
            ''', (estimate_id, service['service_name'], service['price']))
        
        conn.commit()
        return jsonify({'success': True, 'estimate_id': estimate_id, 'estimate_number': estimate_number})
    
    except Exception as e:
        conn.rollback()
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()

@app.route('/estimates')
def list_estimates():
    """List all estimates with bill status."""
    conn = get_db()
    estimates = conn.execute('''
        SELECT * FROM estimates ORDER BY created_at DESC
    ''').fetchall()
    bills = conn.execute('''
        SELECT id, estimate_id, bill_number FROM final_bills
    ''').fetchall()
    conn.close()
    bill_map = {b['estimate_id']: {'id': b['id'], 'bill_number': b['bill_number']} for b in bills}
    return render_template('estimates_list.html', estimates=estimates, bill_map=bill_map)

@app.route('/estimate/<int:estimate_id>')
def view_estimate(estimate_id):
    """View estimate details."""
    conn = get_db()
    estimate = conn.execute("SELECT * FROM estimates WHERE id = ?", (estimate_id,)).fetchone()
    items = conn.execute("SELECT * FROM estimate_items WHERE estimate_id = ?", (estimate_id,)).fetchall()
    services = conn.execute("SELECT * FROM estimate_services WHERE estimate_id = ?", (estimate_id,)).fetchall()
    conn.close()
    
    return render_template('estimate_view.html', estimate=estimate, items=items, services=services)

@app.route('/estimate/<int:estimate_id>/edit')
def edit_estimate(estimate_id):
    """Edit estimate page."""
    conn = get_db()
    estimate = conn.execute("SELECT * FROM estimates WHERE id = ?", (estimate_id,)).fetchone()
    
    if not estimate:
        conn.close()
        return "Estimate not found", 404
    
    items = conn.execute("SELECT * FROM estimate_items WHERE estimate_id = ?", (estimate_id,)).fetchall()
    services = conn.execute("SELECT * FROM estimate_services WHERE estimate_id = ?", (estimate_id,)).fetchall()
    all_parts = conn.execute("SELECT * FROM parts_master ORDER BY category, part_name").fetchall()
    all_services = conn.execute("SELECT * FROM services_master ORDER BY category, name").fetchall()
    
    conn.close()
    
    return render_template('estimate_edit.html', 
                          estimate=estimate, 
                          items=items, 
                          services=services,
                          all_parts=all_parts,
                          all_services=all_services)

@app.route('/api/estimate/<int:estimate_id>/update', methods=['PUT', 'POST'])
def update_estimate(estimate_id):
    """Update estimate details."""
    data = request.json
    conn = get_db()
    
    try:
        # Delete existing items and services
        conn.execute("DELETE FROM estimate_items WHERE estimate_id = ?", (estimate_id,))
        conn.execute("DELETE FROM estimate_services WHERE estimate_id = ?", (estimate_id,))
        
        # Calculate totals
        total_parts = sum(item['quantity'] * item['unit_price'] for item in data.get('items', []))
        total_services = sum(s['price'] for s in data.get('services', []))
        grand_total = total_parts + total_services
        
        # Get company/model/variant names from IDs
        company_name = ''
        model_name = ''
        variant_name = ''
        
        if data.get('company_id'):
            company = conn.execute("SELECT name FROM car_companies WHERE id = ?", (data['company_id'],)).fetchone()
            if company:
                company_name = company['name']
        
        if data.get('model_id'):
            model = conn.execute("SELECT name FROM car_models WHERE id = ?", (data['model_id'],)).fetchone()
            if model:
                model_name = model['name']
        
        if data.get('variant_id'):
            variant = conn.execute("SELECT name FROM car_variants WHERE id = ?", (data['variant_id'],)).fetchone()
            if variant:
                variant_name = variant['name']
        
        # Update estimate
        conn.execute('''
            UPDATE estimates SET 
                customer_name = ?, customer_phone = ?, customer_address = ?,
                vehicle_number = ?, fuel_type = ?, odometer_reading = ?,
                fuel_level = ?, company_name = ?, model_name = ?, variant_name = ?,
                manufacturing_year = ?, notes = ?,
                total_parts_amount = ?, total_service_amount = ?, grand_total = ?
            WHERE id = ?
        ''', (
            data['customer_name'], data.get('customer_phone', ''),
            data.get('customer_address', ''), data['vehicle_number'],
            data.get('fuel_type', 'Petrol'), data.get('odometer_reading', 0),
            data.get('fuel_level', 'Half'), company_name, model_name, variant_name,
            data.get('manufacturing_year'), data.get('notes', ''),
            total_parts, total_services, grand_total,
            estimate_id
        ))
        
        # Insert new items
        for item in data.get('items', []):
            conn.execute('''
                INSERT INTO estimate_items (estimate_id, part_name, part_code, quantity, unit_price, total_price)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (estimate_id, item['part_name'], item.get('part_code', ''),
                  item['quantity'], item['unit_price'], item['quantity'] * item['unit_price']))
        
        # Insert new services
        for service in data.get('services', []):
            conn.execute('''
                INSERT INTO estimate_services (estimate_id, service_name, price)
                VALUES (?, ?, ?)
            ''', (estimate_id, service['service_name'], service['price']))
        
        conn.commit()
        return jsonify({'success': True})
    
    except Exception as e:
        conn.rollback()
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()

@app.route('/api/estimate/<int:estimate_id>/delete', methods=['DELETE'])
def delete_estimate(estimate_id):
    """Delete an estimate."""
    conn = get_db()
    try:
        conn.execute("DELETE FROM estimate_items WHERE estimate_id = ?", (estimate_id,))
        conn.execute("DELETE FROM estimate_services WHERE estimate_id = ?", (estimate_id,))
        conn.execute("DELETE FROM estimates WHERE id = ?", (estimate_id,))
        conn.commit()
        return jsonify({'success': True})
    except Exception as e:
        conn.rollback()
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()


# ---------- PDF GENERATION (CLEAN VERSION - NO TERMS/SIGNATURE) ----------

@app.route('/estimate/<int:estimate_id>/pdf')
def generate_estimate_pdf(estimate_id):
    """Generate clean PDF for estimate - NO terms, NO signature."""
    conn = get_db()
    estimate = conn.execute("SELECT * FROM estimates WHERE id = ?", (estimate_id,)).fetchone()
    items = conn.execute("SELECT * FROM estimate_items WHERE estimate_id = ?", (estimate_id,)).fetchall()
    services = conn.execute("SELECT * FROM estimate_services WHERE estimate_id = ?", (estimate_id,)).fetchall()
    shop = conn.execute("SELECT * FROM shop_settings LIMIT 1").fetchone()
    conn.close()
    
    if not estimate:
        return "Estimate not found", 404
    
    # Convert to dict
    estimate = dict(estimate)
    items = [dict(i) for i in items]
    services = [dict(s) for s in services]
    shop = dict(shop) if shop else {}
    
    # Create PDF
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, 
        pagesize=A4, 
        leftMargin=15*mm, 
        rightMargin=15*mm, 
        topMargin=15*mm, 
        bottomMargin=15*mm
    )
    
    elements = []
    
    # Colors - Professional minimal palette
    primary_color = colors.HexColor('#1a1a2e')
    accent_color = colors.HexColor('#2d3748')
    success_color = colors.HexColor('#2d8a5f')
    light_bg = colors.HexColor('#f8f9fa')
    border_color = colors.HexColor('#e5e5e5')
    
    # ============ HEADER ============
    shop_name = shop.get('shop_name', 'Falak Auto Works')
    shop_address = shop.get('shop_address', '')
    shop_phone = shop.get('shop_phone', '')
    shop_gst = shop.get('gst_number', '')
    
    header_style = ParagraphStyle('Header', fontSize=20, textColor=primary_color, fontName='Helvetica-Bold', alignment=TA_CENTER, spaceAfter=3*mm)
    subheader_style = ParagraphStyle('SubHeader', fontSize=9, textColor=colors.HexColor('#4a5568'), alignment=TA_CENTER, leading=14)
    
    elements.append(Paragraph(shop_name, header_style))
    elements.append(Spacer(1, 2*mm))
    if shop_address:
        elements.append(Paragraph(shop_address, subheader_style))
    if shop_phone:
        elements.append(Paragraph(f"Phone: {shop_phone}", subheader_style))
    if shop_gst:
        elements.append(Paragraph(f"GST: {shop_gst}", subheader_style))
    
    elements.append(Spacer(1, 6*mm))
    
    # Document Type Title - ESTIMATE
    doc_type_style = ParagraphStyle('DocType', fontSize=14, textColor=primary_color, fontName='Helvetica-Bold', alignment=TA_CENTER)
    elements.append(Paragraph("ESTIMATE", doc_type_style))
    elements.append(Spacer(1, 3*mm))
    
    # Estimate Title
    title_style = ParagraphStyle('Title', fontSize=12, textColor=colors.white, fontName='Helvetica-Bold', alignment=TA_CENTER, letterSpacing=1)
    title_table = Table([[Paragraph("REPAIR ESTIMATE", title_style)]], colWidths=[17*cm])
    title_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), primary_color),
        ('TOPPADDING', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
    ]))
    elements.append(title_table)
    elements.append(Spacer(1, 6*mm))
    
    # ============ CUSTOMER & VEHICLE INFO ============
    info_style = ParagraphStyle('Info', fontSize=9, leading=14)
    label_style = ParagraphStyle('Label', fontSize=8, textColor=colors.HexColor('#718096'))
    
    # Customer Info
    customer_data = [
        [Paragraph('<b>CUSTOMER DETAILS</b>', ParagraphStyle('SectionHead', fontSize=10, textColor=primary_color))],
        [Paragraph(f"<b>Name:</b> {estimate['customer_name']}", info_style)],
        [Paragraph(f"<b>Phone:</b> {estimate.get('customer_phone', '-')}", info_style)],
        [Paragraph(f"<b>Address:</b> {estimate.get('customer_address', '-')}", info_style)],
    ]
    
    customer_table = Table(customer_data, colWidths=[8.5*cm])
    customer_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), light_bg),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('BOX', (0, 0), (-1, -1), 0.5, border_color),
    ]))
    
    # Vehicle & Estimate Info
    estimate_data = [
        [Paragraph('<b>VEHICLE & ESTIMATE</b>', ParagraphStyle('SectionHead', fontSize=10, textColor=primary_color))],
        [Paragraph(f"<b>Estimate #:</b> {estimate['estimate_number']}", info_style)],
        [Paragraph(f"<b>Date:</b> {estimate['created_at'][:10]}", info_style)],
        [Paragraph(f"<b>Vehicle:</b> {estimate['vehicle_number']}", info_style)],
        [Paragraph(f"<b>Car:</b> {estimate.get('company_name', '')} {estimate.get('model_name', '')} {estimate.get('variant_name', '')}", info_style)],
        [Paragraph(f"<b>Fuel:</b> {estimate.get('fuel_type', 'Petrol')} | <b>Odometer:</b> {estimate.get('odometer_reading', 0)} km", info_style)],
        [Paragraph(f"<b>Year:</b> {estimate.get('manufacturing_year', '-')} | <b>Fuel Level:</b> {estimate.get('fuel_level', 'Half')}", info_style)],
    ]
    
    estimate_table = Table(estimate_data, colWidths=[8.5*cm])
    estimate_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), light_bg),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('BOX', (0, 0), (-1, -1), 0.5, border_color),
    ]))
    
    wrapper_data = [[customer_table, estimate_table]]
    wrapper_table = Table(wrapper_data, colWidths=[8.5*cm, 8.5*cm])
    wrapper_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ]))
    elements.append(wrapper_table)
    elements.append(Spacer(1, 5*mm))
    
    # ============ PARTS TABLE ============
    if items:
        elements.append(Paragraph('<b>PARTS</b>', ParagraphStyle('SectionTitle', fontSize=11, textColor=primary_color)))
        elements.append(Spacer(1, 2*mm))
        
        parts_data = [['#', 'Part Name', 'Qty', 'Rate', 'Amount']]
        for idx, item in enumerate(items, 1):
            parts_data.append([
                str(idx),
                item['part_name'],
                str(item['quantity']),
                f"Rs. {item['unit_price']:,.0f}",
                f"Rs. {item['total_price']:,.0f}"
            ])
        parts_data.append(['', '', '', Paragraph('<b>Parts Total:</b>', info_style), 
                          Paragraph(f"<b>Rs. {estimate['total_parts_amount']:,.0f}</b>", info_style)])
        
        parts_table = Table(parts_data, colWidths=[1*cm, 9*cm, 1.5*cm, 2.5*cm, 3*cm])
        parts_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), primary_color),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('ALIGN', (0, 0), (0, -1), 'CENTER'),
            ('ALIGN', (2, 0), (-1, -1), 'RIGHT'),
            ('GRID', (0, 0), (-1, -2), 0.5, border_color),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('BACKGROUND', (0, -1), (-1, -1), light_bg),
        ]))
        elements.append(parts_table)
        elements.append(Spacer(1, 5*mm))
    
    # ============ SERVICES TABLE ============
    if services:
        elements.append(Paragraph('<b>SERVICE CHARGES</b>', ParagraphStyle('SectionTitle', fontSize=11, textColor=primary_color)))
        elements.append(Spacer(1, 2*mm))
        
        svc_data = [['#', 'Service Description', 'Amount']]
        for idx, svc in enumerate(services, 1):
            svc_data.append([
                str(idx),
                svc['service_name'],
                f"Rs. {svc['price']:,.0f}"
            ])
        svc_data.append(['', Paragraph('<b>Services Total:</b>', info_style), 
                        Paragraph(f"<b>Rs. {estimate['total_service_amount']:,.0f}</b>", info_style)])
        
        svc_table = Table(svc_data, colWidths=[1*cm, 12*cm, 4*cm])
        svc_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), primary_color),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('ALIGN', (0, 0), (0, -1), 'CENTER'),
            ('ALIGN', (2, 0), (2, -1), 'RIGHT'),
            ('GRID', (0, 0), (-1, -2), 0.5, border_color),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('BACKGROUND', (0, -1), (-1, -1), light_bg),
        ]))
        elements.append(svc_table)
        elements.append(Spacer(1, 5*mm))
    
    # ============ GRAND TOTAL ============
    total_style = ParagraphStyle('Total', fontSize=14, textColor=success_color, fontName='Helvetica-Bold', alignment=TA_RIGHT)
    
    total_data = [
        ['', Paragraph('<b>ESTIMATED TOTAL</b>', ParagraphStyle('TotalLabel', fontSize=12, alignment=TA_RIGHT))],
        ['', Paragraph(f"<b>Rs. {estimate['grand_total']:,.0f}</b>", total_style)],
    ]
    
    total_table = Table(total_data, colWidths=[10*cm, 7*cm])
    total_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
        ('BACKGROUND', (1, 1), (1, 1), colors.HexColor('#f0fff4')),
        ('BOX', (1, 1), (1, 1), 1, success_color),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ]))
    elements.append(total_table)
    
    # ============ AMOUNT IN WORDS ============
    def number_to_words(num):
        ones = ['', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine',
                'Ten', 'Eleven', 'Twelve', 'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen',
                'Seventeen', 'Eighteen', 'Nineteen']
        tens = ['', '', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy', 'Eighty', 'Ninety']
        
        if num == 0:
            return 'Zero'
        
        def two_digits(n):
            if n < 20:
                return ones[n]
            else:
                return tens[n // 10] + ('' if n % 10 == 0 else ' ' + ones[n % 10])
        
        def three_digits(n):
            if n < 100:
                return two_digits(n)
            else:
                return ones[n // 100] + ' Hundred' + ('' if n % 100 == 0 else ' ' + two_digits(n % 100))
        
        num = int(num)
        if num < 1000:
            return three_digits(num)
        elif num < 100000:
            return three_digits(num // 1000) + ' Thousand' + ('' if num % 1000 == 0 else ' ' + three_digits(num % 1000))
        elif num < 10000000:
            lakh_part = num // 100000
            remainder = num % 100000
            return three_digits(lakh_part) + ' Lakh' + ('' if remainder == 0 else ' ' + three_digits(remainder // 1000) + (' Thousand' if remainder // 1000 > 0 else '') + ('' if remainder % 1000 == 0 else ' ' + three_digits(remainder % 1000)))
        else:
            return str(num)
    
    elements.append(Spacer(1, 3*mm))
    amount_words = f"Rupees {number_to_words(estimate['grand_total'])} Only"
    words_style = ParagraphStyle('Words', fontSize=9, textColor=colors.HexColor('#4a5568'), alignment=TA_CENTER)
    elements.append(Paragraph(f"<i>{amount_words}</i>", words_style))
    
    # ============ AUTHORIZED SIGNATURE ONLY ============
    elements.append(Spacer(1, 15*mm))
    
    signature_label_style = ParagraphStyle('SigLabel', fontSize=9, textColor=colors.HexColor('#4a5568'))
    
    # Create signature box - only authorized signature
    sig_data = [
        [
            '',
            Paragraph('<b>Authorized Signature</b>', signature_label_style)
        ],
        [
            '',
            ''
        ],
        [
            '',
            '_' * 25
        ],
        [
            '',
            Paragraph(f"For {shop_name}", ParagraphStyle('SigShop', fontSize=8, textColor=colors.HexColor('#718096')))
        ]
    ]
    
    sig_table = Table(sig_data, colWidths=[11*cm, 6*cm])
    sig_table.setStyle(TableStyle([
        ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
        ('VALIGN', (0, 0), (-1, -1), 'BOTTOM'),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    elements.append(sig_table)
    
    # ============ FOOTER ============
    elements.append(Spacer(1, 10*mm))
    footer_style = ParagraphStyle('Footer', fontSize=8, textColor=colors.HexColor('#718096'), alignment=TA_CENTER)
    elements.append(Paragraph(f"Generated on: {datetime.now().strftime('%d-%b-%Y %H:%M')}", footer_style))
    elements.append(Spacer(1, 2*mm))
    elements.append(Paragraph(shop.get('footer_text', 'Thank you for choosing our services!'), footer_style))
    
    doc.build(elements)
    buffer.seek(0)
    
    return send_file(
        buffer,
        as_attachment=True,
        download_name=f"Estimate_{estimate['estimate_number']}.pdf",
        mimetype='application/pdf'
    )


# ---------- BILL ROUTES ----------

@app.route('/bills')
def list_bills():
    """List all bills."""
    conn = get_db()
    bills = conn.execute('''
        SELECT b.*, e.estimate_number, e.customer_name, e.vehicle_number 
        FROM final_bills b 
        JOIN estimates e ON b.estimate_id = e.id 
        ORDER BY b.created_at DESC
    ''').fetchall()
    conn.close()
    return render_template('bills_list.html', bills=bills)

@app.route('/bill/<int:bill_id>')
def view_bill(bill_id):
    """View bill details."""
    conn = get_db()
    bill = conn.execute("SELECT * FROM final_bills WHERE id = ?", (bill_id,)).fetchone()
    if not bill:
        conn.close()
        return "Bill not found", 404
    
    estimate = conn.execute("SELECT * FROM estimates WHERE id = ?", (bill['estimate_id'],)).fetchone()
    items = conn.execute("SELECT * FROM final_bill_items WHERE bill_id = ?", (bill_id,)).fetchall()
    services = conn.execute("SELECT * FROM final_bill_services WHERE bill_id = ?", (bill_id,)).fetchall()
    conn.close()
    
    return render_template('bill_view.html', bill=bill, estimate=estimate, items=items, services=services)

@app.route('/bill/<int:bill_id>/edit')
def edit_bill(bill_id):
    """Edit bill page."""
    conn = get_db()
    bill = conn.execute("SELECT * FROM final_bills WHERE id = ?", (bill_id,)).fetchone()
    if not bill:
        conn.close()
        return "Bill not found", 404
    
    estimate = conn.execute("SELECT * FROM estimates WHERE id = ?", (bill['estimate_id'],)).fetchone()
    items = conn.execute("SELECT * FROM final_bill_items WHERE bill_id = ?", (bill_id,)).fetchall()
    services = conn.execute("SELECT * FROM final_bill_services WHERE bill_id = ?", (bill_id,)).fetchall()
    all_parts = conn.execute("SELECT * FROM parts_master ORDER BY category, part_name").fetchall()
    all_services = conn.execute("SELECT * FROM services_master ORDER BY category, name").fetchall()
    conn.close()
    
    return render_template('bill_edit.html', 
                          bill=bill, 
                          estimate=estimate,
                          items=items, 
                          services=services,
                          variant_parts=all_parts,
                          all_services=all_services)

@app.route('/estimate/<int:estimate_id>/create-bill')
def create_bill_from_estimate(estimate_id):
    """Show form to create bill from estimate."""
    conn = get_db()
    estimate = conn.execute("SELECT * FROM estimates WHERE id = ?", (estimate_id,)).fetchone()
    if not estimate:
        conn.close()
        return "Estimate not found", 404
    
    items = conn.execute("SELECT * FROM estimate_items WHERE estimate_id = ?", (estimate_id,)).fetchall()
    services = conn.execute("SELECT * FROM estimate_services WHERE estimate_id = ?", (estimate_id,)).fetchall()
    all_parts = conn.execute("SELECT * FROM parts_master ORDER BY category, part_name").fetchall()
    all_services = conn.execute("SELECT * FROM services_master ORDER BY category, name").fetchall()
    conn.close()
    
    return render_template('bill_form.html', 
                          estimate=estimate, 
                          items=items, 
                          services=services,
                          variant_parts=all_parts,
                          all_services=all_services)

@app.route('/estimate/<int:estimate_id>/final-bill')
def open_final_bill(estimate_id):
    """Open final bill for an estimate - auto-create if not exists, then redirect to edit."""
    conn = get_db()
    existing = conn.execute("SELECT id FROM final_bills WHERE estimate_id = ?", (estimate_id,)).fetchone()
    if existing:
        conn.close()
        return redirect(url_for('edit_bill', bill_id=existing['id']))

    estimate = conn.execute("SELECT * FROM estimates WHERE id = ?", (estimate_id,)).fetchone()
    if not estimate:
        conn.close()
        return "Estimate not found", 404

    items = conn.execute("SELECT * FROM estimate_items WHERE estimate_id = ?", (estimate_id,)).fetchall()
    services = conn.execute("SELECT * FROM estimate_services WHERE estimate_id = ?", (estimate_id,)).fetchall()

    estimate = dict(estimate)
    items = [dict(i) for i in items]
    services = [dict(s) for s in services]

    bill_number = generate_bill_number()
    original_parts_total = estimate['total_parts_amount']
    original_service_total = estimate['total_service_amount']
    final_total = original_parts_total + original_service_total

    cursor = conn.cursor()
    try:
        cursor.execute('''
            INSERT INTO final_bills (
                bill_number, estimate_id, customer_name, customer_phone, customer_address,
                vehicle_number, company_name, model_name, variant_name,
                original_parts_total, original_service_total,
                removed_parts_total, removed_service_total,
                additional_parts_total, additional_service_total,
                final_total, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 0, 0, ?, ?)
        ''', (
            bill_number, estimate_id,
            estimate['customer_name'], estimate.get('customer_phone', ''),
            estimate.get('customer_address', ''), estimate['vehicle_number'],
            estimate.get('company_name', ''), estimate.get('model_name', ''),
            estimate.get('variant_name', ''),
            original_parts_total, original_service_total,
            final_total, estimate.get('notes', '')
        ))
        bill_id = cursor.lastrowid

        for item in items:
            cursor.execute('''
                INSERT INTO final_bill_items (
                    bill_id, part_name, part_code, quantity, unit_price, total_price,
                    item_type, is_removed
                ) VALUES (?, ?, ?, ?, ?, ?, 'original', 0)
            ''', (bill_id, item['part_name'], item.get('part_code', ''),
                  item['quantity'], item['unit_price'], item['total_price']))

        for svc in services:
            cursor.execute('''
                INSERT INTO final_bill_services (
                    bill_id, service_name, price, service_type, is_removed
                ) VALUES (?, ?, ?, 'original', 0)
            ''', (bill_id, svc['service_name'], svc['price']))

        conn.commit()
    except Exception as e:
        conn.rollback()
        conn.close()
        return f"Error creating bill: {e}", 500
    finally:
        conn.close()

    return redirect(url_for('edit_bill', bill_id=bill_id))


@app.route('/api/bill/<int:bill_id>', methods=['GET'])
def get_bill(bill_id):
    """Get full bill data as JSON for the edit page."""
    conn = get_db()
    try:
        bill = conn.execute("SELECT * FROM final_bills WHERE id = ?", (bill_id,)).fetchone()
        if not bill:
            return jsonify({'success': False, 'error': 'Bill not found'}), 404

        estimate = conn.execute("SELECT * FROM estimates WHERE id = ?", (bill['estimate_id'],)).fetchone()
        items = conn.execute("SELECT * FROM final_bill_items WHERE bill_id = ? ORDER BY item_type, id", (bill_id,)).fetchall()
        services = conn.execute("SELECT * FROM final_bill_services WHERE bill_id = ? ORDER BY service_type, id", (bill_id,)).fetchall()
        variant_parts = conn.execute("SELECT * FROM parts_master ORDER BY category, part_name").fetchall()
        all_services = conn.execute("SELECT * FROM services_master ORDER BY category, name").fetchall()

        bill_dict = dict(bill)
        estimate_dict = dict(estimate) if estimate else {}

        # Fill customer fields from estimate if bill fields are empty
        for field in ['customer_name', 'customer_phone', 'customer_address', 'vehicle_number']:
            if not bill_dict.get(field) and estimate_dict.get(field):
                bill_dict[field] = estimate_dict[field]

        # Always include car details from estimate
        bill_dict['company_name'] = bill_dict.get('company_name') or estimate_dict.get('company_name', '')
        bill_dict['model_name'] = bill_dict.get('model_name') or estimate_dict.get('model_name', '')
        bill_dict['variant_name'] = bill_dict.get('variant_name') or estimate_dict.get('variant_name', '')

        return jsonify({
            'success': True,
            'bill': {
                **bill_dict,
                'items': [dict(i) for i in items],
                'services': [dict(s) for s in services],
            },
            'variant_parts': [dict(p) for p in variant_parts],
            'all_services': [dict(s) for s in all_services],
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()


@app.route('/api/bill', methods=['POST'])
def create_bill():
    """Create a new bill from estimate."""
    data = request.json
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        estimate_id = data['estimate_id']
        estimate = conn.execute("SELECT * FROM estimates WHERE id = ?", (estimate_id,)).fetchone()
        if not estimate:
            return jsonify({'success': False, 'error': 'Estimate not found'}), 404
        
        estimate = dict(estimate)
        bill_number = generate_bill_number()
        
        # Calculate final total
        original_total = data.get('original_parts_total', 0) + data.get('original_service_total', 0)
        removed_total = data.get('removed_parts_total', 0) + data.get('removed_service_total', 0)
        additional_total = data.get('additional_parts_total', 0) + data.get('additional_service_total', 0)
        final_total = original_total - removed_total + additional_total
        
        # Insert bill
        cursor.execute('''
            INSERT INTO final_bills (
                bill_number, estimate_id, customer_name, customer_phone, customer_address,
                vehicle_number, company_name, model_name, variant_name,
                original_parts_total, original_service_total,
                removed_parts_total, removed_service_total,
                additional_parts_total, additional_service_total,
                final_total, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            bill_number, estimate_id,
            estimate['customer_name'], estimate.get('customer_phone', ''),
            estimate.get('customer_address', ''), estimate['vehicle_number'],
            estimate.get('company_name', ''), estimate.get('model_name', ''),
            estimate.get('variant_name', ''),
            data.get('original_parts_total', 0), data.get('original_service_total', 0),
            data.get('removed_parts_total', 0), data.get('removed_service_total', 0),
            data.get('additional_parts_total', 0), data.get('additional_service_total', 0),
            final_total, data.get('notes', '')
        ))
        
        bill_id = cursor.lastrowid
        
        # Insert original items
        for item in data.get('original_items', []):
            cursor.execute('''
                INSERT INTO final_bill_items (
                    bill_id, part_name, part_code, quantity, unit_price, total_price,
                    item_type, is_removed
                ) VALUES (?, ?, ?, ?, ?, ?, 'original', ?)
            ''', (
                bill_id, item['part_name'], item.get('part_code', ''),
                item['quantity'], item['unit_price'], item['total_price'],
                1 if item.get('is_removed') else 0
            ))
        
        # Insert additional items
        for item in data.get('additional_items', []):
            cursor.execute('''
                INSERT INTO final_bill_items (
                    bill_id, part_name, part_code, quantity, unit_price, total_price,
                    item_type, is_removed
                ) VALUES (?, ?, ?, ?, ?, ?, 'additional', 0)
            ''', (
                bill_id, item['part_name'], item.get('part_code', ''),
                item['quantity'], item['unit_price'], item['total_price']
            ))
        
        # Insert original services
        for svc in data.get('original_services', []):
            cursor.execute('''
                INSERT INTO final_bill_services (
                    bill_id, service_name, price, service_type, is_removed
                ) VALUES (?, ?, ?, 'original', ?)
            ''', (
                bill_id, svc['service_name'], svc['price'],
                1 if svc.get('is_removed') else 0
            ))
        
        # Insert additional services
        for svc in data.get('additional_services', []):
            cursor.execute('''
                INSERT INTO final_bill_services (
                    bill_id, service_name, price, service_type, is_removed
                ) VALUES (?, ?, ?, 'additional', 0)
            ''', (bill_id, svc['service_name'], svc['price']))
        
        conn.commit()
        return jsonify({'success': True, 'bill_id': bill_id, 'bill_number': bill_number})
    
    except Exception as e:
        conn.rollback()
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()

@app.route('/api/bill/<int:bill_id>/update', methods=['POST'])
def update_bill(bill_id):
    """Update bill customer info and notes."""
    data = request.json
    conn = get_db()
    try:
        conn.execute('''
            UPDATE final_bills SET
                customer_name = ?, customer_phone = ?, customer_address = ?,
                vehicle_number = ?, notes = ?
            WHERE id = ?
        ''', (
            data.get('customer_name', ''), data.get('customer_phone', ''),
            data.get('customer_address', ''), data.get('vehicle_number', ''),
            data.get('notes', ''), bill_id
        ))
        conn.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()

@app.route('/api/bill/<int:bill_id>/item/<int:item_id>/toggle-remove', methods=['POST'])
def toggle_bill_item_remove(bill_id, item_id):
    """Toggle removed status of a bill item."""
    conn = get_db()
    try:
        item = conn.execute("SELECT * FROM final_bill_items WHERE id = ? AND bill_id = ?", (item_id, bill_id)).fetchone()
        if not item:
            return jsonify({'success': False, 'error': 'Item not found'}), 404
        
        new_status = 0 if item['is_removed'] else 1
        conn.execute("UPDATE final_bill_items SET is_removed = ? WHERE id = ?", (new_status, item_id))
        
        # Recalculate bill totals
        recalculate_bill_totals(conn, bill_id)
        conn.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()

@app.route('/api/bill/<int:bill_id>/service/<int:service_id>/toggle-remove', methods=['POST'])
def toggle_bill_service_remove(bill_id, service_id):
    """Toggle removed status of a bill service."""
    conn = get_db()
    try:
        svc = conn.execute("SELECT * FROM final_bill_services WHERE id = ? AND bill_id = ?", (service_id, bill_id)).fetchone()
        if not svc:
            return jsonify({'success': False, 'error': 'Service not found'}), 404
        
        new_status = 0 if svc['is_removed'] else 1
        conn.execute("UPDATE final_bill_services SET is_removed = ? WHERE id = ?", (new_status, service_id))
        
        recalculate_bill_totals(conn, bill_id)
        conn.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()

@app.route('/api/bill/<int:bill_id>/item/<int:item_id>/update', methods=['POST'])
def update_bill_item(bill_id, item_id):
    """Update a bill item."""
    data = request.json
    conn = get_db()
    try:
        total_price = data['quantity'] * data['unit_price']
        conn.execute('''
            UPDATE final_bill_items SET
                part_name = ?, part_code = ?, quantity = ?, unit_price = ?, total_price = ?
            WHERE id = ? AND bill_id = ?
        ''', (
            data['part_name'], data.get('part_code', ''),
            data['quantity'], data['unit_price'], total_price,
            item_id, bill_id
        ))
        recalculate_bill_totals(conn, bill_id)
        conn.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()

@app.route('/api/bill/<int:bill_id>/item/<int:item_id>/delete', methods=['POST'])
def delete_bill_item(bill_id, item_id):
    """Delete a bill item (only additional items)."""
    conn = get_db()
    try:
        conn.execute("DELETE FROM final_bill_items WHERE id = ? AND bill_id = ? AND item_type = 'additional'", (item_id, bill_id))
        recalculate_bill_totals(conn, bill_id)
        conn.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()

@app.route('/api/bill/<int:bill_id>/item/add', methods=['POST'])
def add_bill_item(bill_id):
    """Add a new item to bill."""
    data = request.json
    conn = get_db()
    cursor = conn.cursor()
    try:
        total_price = data['quantity'] * data['unit_price']
        cursor.execute('''
            INSERT INTO final_bill_items (
                bill_id, part_name, part_code, quantity, unit_price, total_price,
                item_type, is_removed
            ) VALUES (?, ?, ?, ?, ?, ?, 'additional', 0)
        ''', (
            bill_id, data['part_name'], data.get('part_code', ''),
            data['quantity'], data['unit_price'], total_price
        ))
        recalculate_bill_totals(conn, bill_id)
        conn.commit()
        return jsonify({'success': True, 'id': cursor.lastrowid})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()

@app.route('/api/bill/<int:bill_id>/service/<int:service_id>/update', methods=['POST'])
def update_bill_service(bill_id, service_id):
    """Update a bill service."""
    data = request.json
    conn = get_db()
    try:
        conn.execute('''
            UPDATE final_bill_services SET service_name = ?, price = ?
            WHERE id = ? AND bill_id = ?
        ''', (data['service_name'], data['price'], service_id, bill_id))
        recalculate_bill_totals(conn, bill_id)
        conn.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()

@app.route('/api/bill/<int:bill_id>/service/<int:service_id>/delete', methods=['POST'])
def delete_bill_service(bill_id, service_id):
    """Delete a bill service (only additional services)."""
    conn = get_db()
    try:
        conn.execute("DELETE FROM final_bill_services WHERE id = ? AND bill_id = ? AND service_type = 'additional'", (service_id, bill_id))
        recalculate_bill_totals(conn, bill_id)
        conn.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()

@app.route('/api/bill/<int:bill_id>/service/add', methods=['POST'])
def add_bill_service(bill_id):
    """Add a new service to bill."""
    data = request.json
    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute('''
            INSERT INTO final_bill_services (
                bill_id, service_name, price, service_type, is_removed
            ) VALUES (?, ?, ?, 'additional', 0)
        ''', (bill_id, data['service_name'], data['price']))
        recalculate_bill_totals(conn, bill_id)
        conn.commit()
        return jsonify({'success': True, 'id': cursor.lastrowid})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()

def recalculate_bill_totals(conn, bill_id):
    """Recalculate bill totals based on items and services."""
    # Original parts that are NOT removed
    original_parts = conn.execute('''
        SELECT SUM(total_price) FROM final_bill_items 
        WHERE bill_id = ? AND item_type = 'original' AND is_removed = 0
    ''', (bill_id,)).fetchone()[0] or 0
    
    # Removed parts total
    removed_parts = conn.execute('''
        SELECT SUM(total_price) FROM final_bill_items 
        WHERE bill_id = ? AND item_type = 'original' AND is_removed = 1
    ''', (bill_id,)).fetchone()[0] or 0
    
    # Additional parts
    additional_parts = conn.execute('''
        SELECT SUM(total_price) FROM final_bill_items 
        WHERE bill_id = ? AND item_type = 'additional'
    ''', (bill_id,)).fetchone()[0] or 0
    
    # Original services that are NOT removed
    original_services = conn.execute('''
        SELECT SUM(price) FROM final_bill_services 
        WHERE bill_id = ? AND service_type = 'original' AND is_removed = 0
    ''', (bill_id,)).fetchone()[0] or 0
    
    # Removed services total
    removed_services = conn.execute('''
        SELECT SUM(price) FROM final_bill_services 
        WHERE bill_id = ? AND service_type = 'original' AND is_removed = 1
    ''', (bill_id,)).fetchone()[0] or 0
    
    # Additional services
    additional_services = conn.execute('''
        SELECT SUM(price) FROM final_bill_services 
        WHERE bill_id = ? AND service_type = 'additional'
    ''', (bill_id,)).fetchone()[0] or 0
    
    # Get original totals from estimate
    bill = conn.execute("SELECT estimate_id FROM final_bills WHERE id = ?", (bill_id,)).fetchone()
    estimate = conn.execute("SELECT total_parts_amount, total_service_amount FROM estimates WHERE id = ?", (bill['estimate_id'],)).fetchone()
    
    original_parts_total = estimate['total_parts_amount']
    original_service_total = estimate['total_service_amount']
    
    final_total = (original_parts_total - removed_parts + additional_parts +
                   original_service_total - removed_services + additional_services)
    
    conn.execute('''
        UPDATE final_bills SET
            removed_parts_total = ?, removed_service_total = ?,
            additional_parts_total = ?, additional_service_total = ?,
            final_total = ?
        WHERE id = ?
    ''', (removed_parts, removed_services, additional_parts, additional_services, final_total, bill_id))


@app.route('/bill/<int:bill_id>/pdf')
def generate_bill_pdf(bill_id):
    """Generate PDF for final bill with INVOICE title."""
    conn = get_db()
    bill = conn.execute("SELECT * FROM final_bills WHERE id = ?", (bill_id,)).fetchone()
    if not bill:
        conn.close()
        return "Bill not found", 404
    
    estimate = conn.execute("SELECT * FROM estimates WHERE id = ?", (bill['estimate_id'],)).fetchone()
    items = conn.execute("SELECT * FROM final_bill_items WHERE bill_id = ? AND is_removed = 0", (bill_id,)).fetchall()
    services = conn.execute("SELECT * FROM final_bill_services WHERE bill_id = ? AND is_removed = 0", (bill_id,)).fetchall()
    shop = conn.execute("SELECT * FROM shop_settings LIMIT 1").fetchone()
    conn.close()
    
    # Convert to dict
    bill = dict(bill)
    estimate = dict(estimate)
    items = [dict(i) for i in items]
    services = [dict(s) for s in services]
    shop = dict(shop) if shop else {}
    
    # Create PDF
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, 
        pagesize=A4, 
        leftMargin=15*mm, 
        rightMargin=15*mm, 
        topMargin=15*mm, 
        bottomMargin=15*mm
    )
    
    elements = []
    
    # Colors
    primary_color = colors.HexColor('#1a1a2e')
    success_color = colors.HexColor('#2d8a5f')
    light_bg = colors.HexColor('#f8f9fa')
    border_color = colors.HexColor('#e5e5e5')
    
    # Header
    shop_name = shop.get('shop_name', 'Falak Auto Works')
    shop_address = shop.get('shop_address', '')
    shop_phone = shop.get('shop_phone', '')
    shop_gst = shop.get('gst_number', '')
    
    header_style = ParagraphStyle('Header', fontSize=20, textColor=primary_color, fontName='Helvetica-Bold', alignment=TA_CENTER, spaceAfter=3*mm)
    subheader_style = ParagraphStyle('SubHeader', fontSize=9, textColor=colors.HexColor('#4a5568'), alignment=TA_CENTER, leading=14)
    
    elements.append(Paragraph(shop_name, header_style))
    elements.append(Spacer(1, 2*mm))
    if shop_address:
        elements.append(Paragraph(shop_address, subheader_style))
    if shop_phone:
        elements.append(Paragraph(f"Phone: {shop_phone}", subheader_style))
    if shop_gst:
        elements.append(Paragraph(f"GST: {shop_gst}", subheader_style))
    
    elements.append(Spacer(1, 6*mm))
    
    # Document Type Title - INVOICE
    doc_type_style = ParagraphStyle('DocType', fontSize=14, textColor=primary_color, fontName='Helvetica-Bold', alignment=TA_CENTER)
    elements.append(Paragraph("INVOICE", doc_type_style))
    elements.append(Spacer(1, 3*mm))
    
    # Invoice Title
    title_style = ParagraphStyle('Title', fontSize=12, textColor=colors.white, fontName='Helvetica-Bold', alignment=TA_CENTER, letterSpacing=1)
    title_table = Table([[Paragraph("FINAL BILL", title_style)]], colWidths=[17*cm])
    title_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), primary_color),
        ('TOPPADDING', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
    ]))
    elements.append(title_table)
    elements.append(Spacer(1, 6*mm))
    
    info_style = ParagraphStyle('Info', fontSize=9, leading=14)
    
    # Customer Info
    customer_data = [
        [Paragraph('<b>CUSTOMER DETAILS</b>', ParagraphStyle('SectionHead', fontSize=10, textColor=primary_color))],
        [Paragraph(f"<b>Name:</b> {bill.get('customer_name', estimate['customer_name'])}", info_style)],
        [Paragraph(f"<b>Phone:</b> {bill.get('customer_phone', estimate.get('customer_phone', '-'))}", info_style)],
        [Paragraph(f"<b>Address:</b> {bill.get('customer_address', estimate.get('customer_address', '-'))}", info_style)],
    ]
    
    customer_table = Table(customer_data, colWidths=[8.5*cm])
    customer_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), light_bg),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('BOX', (0, 0), (-1, -1), 0.5, border_color),
    ]))
    
    # Bill & Vehicle Info
    bill_info_data = [
        [Paragraph('<b>BILL & VEHICLE</b>', ParagraphStyle('SectionHead', fontSize=10, textColor=primary_color))],
        [Paragraph(f"<b>Invoice #:</b> {bill['bill_number']}", info_style)],
        [Paragraph(f"<b>Date:</b> {bill['created_at'][:10]}", info_style)],
        [Paragraph(f"<b>Estimate #:</b> {estimate['estimate_number']}", info_style)],
        [Paragraph(f"<b>Vehicle:</b> {bill.get('vehicle_number', estimate['vehicle_number'])}", info_style)],
        [Paragraph(f"<b>Car:</b> {bill.get('company_name', '')} {bill.get('model_name', '')} {bill.get('variant_name', '')}", info_style)],
    ]
    
    bill_table = Table(bill_info_data, colWidths=[8.5*cm])
    bill_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), light_bg),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('BOX', (0, 0), (-1, -1), 0.5, border_color),
    ]))
    
    wrapper_data = [[customer_table, bill_table]]
    wrapper_table = Table(wrapper_data, colWidths=[8.5*cm, 8.5*cm])
    wrapper_table.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP')]))
    elements.append(wrapper_table)
    elements.append(Spacer(1, 5*mm))
    
    # Parts Table
    if items:
        elements.append(Paragraph('<b>PARTS</b>', ParagraphStyle('SectionTitle', fontSize=11, textColor=primary_color)))
        elements.append(Spacer(1, 2*mm))
        
        parts_data = [['#', 'Part Name', 'Qty', 'Rate', 'Amount']]
        for idx, item in enumerate(items, 1):
            parts_data.append([
                str(idx),
                item['part_name'],
                str(item['quantity']),
                f"Rs. {item['unit_price']:,.0f}",
                f"Rs. {item['total_price']:,.0f}"
            ])
        
        parts_total = sum(i['total_price'] for i in items)
        parts_data.append(['', '', '', Paragraph('<b>Parts Total:</b>', info_style), 
                          Paragraph(f"<b>Rs. {parts_total:,.0f}</b>", info_style)])
        
        parts_table = Table(parts_data, colWidths=[1*cm, 9*cm, 1.5*cm, 2.5*cm, 3*cm])
        parts_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), primary_color),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('ALIGN', (0, 0), (0, -1), 'CENTER'),
            ('ALIGN', (2, 0), (-1, -1), 'RIGHT'),
            ('GRID', (0, 0), (-1, -2), 0.5, border_color),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('BACKGROUND', (0, -1), (-1, -1), light_bg),
        ]))
        elements.append(parts_table)
        elements.append(Spacer(1, 5*mm))
    
    # Services Table
    if services:
        elements.append(Paragraph('<b>SERVICE CHARGES</b>', ParagraphStyle('SectionTitle', fontSize=11, textColor=primary_color)))
        elements.append(Spacer(1, 2*mm))
        
        svc_data = [['#', 'Service Description', 'Amount']]
        for idx, svc in enumerate(services, 1):
            svc_data.append([
                str(idx),
                svc['service_name'],
                f"Rs. {svc['price']:,.0f}"
            ])
        
        services_total = sum(s['price'] for s in services)
        svc_data.append(['', Paragraph('<b>Services Total:</b>', info_style), 
                        Paragraph(f"<b>Rs. {services_total:,.0f}</b>", info_style)])
        
        svc_table = Table(svc_data, colWidths=[1*cm, 12*cm, 4*cm])
        svc_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), primary_color),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('ALIGN', (0, 0), (0, -1), 'CENTER'),
            ('ALIGN', (2, 0), (2, -1), 'RIGHT'),
            ('GRID', (0, 0), (-1, -2), 0.5, border_color),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('BACKGROUND', (0, -1), (-1, -1), light_bg),
        ]))
        elements.append(svc_table)
        elements.append(Spacer(1, 5*mm))
    
    # Grand Total
    total_style = ParagraphStyle('Total', fontSize=14, textColor=success_color, fontName='Helvetica-Bold', alignment=TA_RIGHT)
    
    total_data = [
        ['', Paragraph('<b>FINAL TOTAL</b>', ParagraphStyle('TotalLabel', fontSize=12, alignment=TA_RIGHT))],
        ['', Paragraph(f"<b>Rs. {bill['final_total']:,.0f}</b>", total_style)],
    ]
    
    total_table = Table(total_data, colWidths=[10*cm, 7*cm])
    total_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
        ('BACKGROUND', (1, 1), (1, 1), colors.HexColor('#f0fff4')),
        ('BOX', (1, 1), (1, 1), 1, success_color),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ]))
    elements.append(total_table)
    
    # Signature - only authorized
    elements.append(Spacer(1, 15*mm))
    signature_label_style = ParagraphStyle('SigLabel', fontSize=9, textColor=colors.HexColor('#4a5568'))
    
    sig_data = [
        ['', Paragraph('<b>Authorized Signature</b>', signature_label_style)],
        ['', ''],
        ['', '_' * 25],
        ['', Paragraph(f"For {shop_name}", ParagraphStyle('SigShop', fontSize=8, textColor=colors.HexColor('#718096')))]
    ]
    
    sig_table = Table(sig_data, colWidths=[11*cm, 6*cm])
    sig_table.setStyle(TableStyle([
        ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
        ('VALIGN', (0, 0), (-1, -1), 'BOTTOM'),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    elements.append(sig_table)
    
    # Footer
    elements.append(Spacer(1, 10*mm))
    footer_style = ParagraphStyle('Footer', fontSize=8, textColor=colors.HexColor('#718096'), alignment=TA_CENTER)
    elements.append(Paragraph(f"Generated on: {datetime.now().strftime('%d-%b-%Y %H:%M')}", footer_style))
    elements.append(Spacer(1, 2*mm))
    elements.append(Paragraph(shop.get('footer_text', 'Thank you for choosing our services!'), footer_style))
    
    doc.build(elements)
    buffer.seek(0)
    
    return send_file(
        buffer,
        as_attachment=True,
        download_name=f"Invoice_{bill['bill_number']}.pdf",
        mimetype='application/pdf'
    )


# ---------- SETTINGS ----------

@app.route('/settings')
def settings_page():
    """Shop settings page."""
    conn = get_db()
    settings = conn.execute("SELECT * FROM shop_settings LIMIT 1").fetchone()
    conn.close()
    return render_template('settings.html', settings=settings)

@app.route('/api/settings', methods=['POST'])
def update_settings():
    """Update shop settings."""
    data = request.json
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('''
        UPDATE shop_settings SET
            shop_name = ?, owner_name = ?, shop_address = ?, shop_phone = ?,
            shop_email = ?, gst_number = ?, footer_text = ?,
            bank_name = ?, account_name = ?, account_number = ?,
            ifsc_code = ?, upi_id = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = 1
    ''', (
        data.get('shop_name', ''),
        data.get('owner_name', ''),
        data.get('address', ''),
        data.get('phone', ''),
        data.get('email', ''),
        data.get('gst_number', ''),
        data.get('footer_text', ''),
        data.get('bank_name', ''),
        data.get('account_name', ''),
        data.get('account_number', ''),
        data.get('ifsc_code', ''),
        data.get('upi_id', '')
    ))
    
    conn.commit()
    conn.close()
    return jsonify({'success': True})


# ---------- MASTER DATA ----------

@app.route('/master-data')
@app.route('/master')
def master_data():
    """Master data management page."""
    conn = get_db()
    companies = conn.execute("SELECT * FROM car_companies ORDER BY name").fetchall()
    models = conn.execute("SELECT * FROM car_models ORDER BY name").fetchall()
    variants = conn.execute("SELECT * FROM car_variants ORDER BY name").fetchall()
    parts = conn.execute("SELECT id, part_name as name, default_price as price, category FROM parts_master ORDER BY category, part_name").fetchall()
    services = conn.execute("SELECT id, name, default_price as price, category FROM services_master ORDER BY category, name").fetchall()
    conn.close()
    return render_template('master_data.html', companies=companies, models=models, variants=variants, parts=parts, services=services)

@app.route('/api/master/part', methods=['POST'])
def add_part():
    """Add new part."""
    data = request.json
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cursor.execute('''
            INSERT INTO parts_master (part_name, part_code, default_price, category)
            VALUES (?, ?, ?, ?)
        ''', (data['part_name'], data.get('part_code', ''), data.get('default_price', 0), data.get('category', 'General')))
        conn.commit()
        return jsonify({'success': True, 'id': cursor.lastrowid})
    except sqlite3.IntegrityError:
        return jsonify({'success': False, 'error': 'Part already exists'}), 400
    finally:
        conn.close()

@app.route('/api/part', methods=['POST'])
def add_part_new():
    """Add new part (new API format)."""
    data = request.json
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cursor.execute('''
            INSERT INTO parts_master (part_name, default_price, category)
            VALUES (?, ?, ?)
        ''', (data['name'], data.get('price', 0), data.get('category', 'General')))
        conn.commit()
        return jsonify({'success': True, 'id': cursor.lastrowid})
    except sqlite3.IntegrityError:
        return jsonify({'success': False, 'error': 'Part already exists'}), 400
    finally:
        conn.close()

@app.route('/api/part/<int:part_id>', methods=['PUT'])
def update_part(part_id):
    """Update a part."""
    data = request.json
    conn = get_db()
    try:
        conn.execute('''
            UPDATE parts_master SET part_name = ?, default_price = ?, category = ?
            WHERE id = ?
        ''', (data['name'], data.get('price', 0), data.get('category', 'General'), part_id))
        conn.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()

@app.route('/api/part/<int:part_id>', methods=['DELETE'])
def delete_part(part_id):
    """Delete a part."""
    conn = get_db()
    try:
        conn.execute("DELETE FROM parts_master WHERE id = ?", (part_id,))
        conn.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()

@app.route('/api/master/service', methods=['POST'])
def add_service():
    """Add new service."""
    data = request.json
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cursor.execute('''
            INSERT INTO services_master (name, default_price, category)
            VALUES (?, ?, ?)
        ''', (data['name'], data['default_price'], data.get('category', 'Labor')))
        conn.commit()
        return jsonify({'success': True, 'id': cursor.lastrowid})
    except sqlite3.IntegrityError:
        return jsonify({'success': False, 'error': 'Service already exists'}), 400
    finally:
        conn.close()

@app.route('/api/service', methods=['POST'])
def add_service_new():
    """Add new service (new API format)."""
    data = request.json
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cursor.execute('''
            INSERT INTO services_master (name, default_price, category)
            VALUES (?, ?, ?)
        ''', (data['name'], data.get('price', 0), data.get('category', 'Labor')))
        conn.commit()
        return jsonify({'success': True, 'id': cursor.lastrowid})
    except sqlite3.IntegrityError:
        return jsonify({'success': False, 'error': 'Service already exists'}), 400
    finally:
        conn.close()

@app.route('/api/service/<int:service_id>', methods=['PUT'])
def update_service(service_id):
    """Update a service."""
    data = request.json
    conn = get_db()
    try:
        conn.execute('''
            UPDATE services_master SET name = ?, default_price = ?, category = ?
            WHERE id = ?
        ''', (data['name'], data.get('price', 0), data.get('category', 'Labor'), service_id))
        conn.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()

@app.route('/api/service/<int:service_id>', methods=['DELETE'])
def delete_service(service_id):
    """Delete a service."""
    conn = get_db()
    try:
        conn.execute("DELETE FROM services_master WHERE id = ?", (service_id,))
        conn.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()

# ---------- COMPANY & MODEL MANAGEMENT ----------

@app.route('/api/company', methods=['POST'])
@app.route('/api/master/company', methods=['POST'])
def add_company():
    """Add new car company."""
    data = request.json
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cursor.execute("INSERT INTO car_companies (name, country) VALUES (?, ?)", 
                      (data['name'], data.get('country', '')))
        conn.commit()
        return jsonify({'success': True, 'id': cursor.lastrowid})
    except sqlite3.IntegrityError:
        return jsonify({'success': False, 'error': 'Company already exists'}), 400
    finally:
        conn.close()

@app.route('/api/company/<int:company_id>', methods=['DELETE'])
def delete_company(company_id):
    """Delete a car company and all its models."""
    conn = get_db()
    try:
        # Get all models for this company
        models = conn.execute("SELECT id FROM car_models WHERE company_id = ?", (company_id,)).fetchall()
        
        # Delete all variants for these models
        for model in models:
            conn.execute("DELETE FROM car_variants WHERE model_id = ?", (model['id'],))
        
        # Delete all models
        conn.execute("DELETE FROM car_models WHERE company_id = ?", (company_id,))
        
        # Delete the company
        conn.execute("DELETE FROM car_companies WHERE id = ?", (company_id,))
        
        conn.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()

@app.route('/api/model', methods=['POST'])
@app.route('/api/master/model', methods=['POST'])
def add_model():
    """Add new car model."""
    data = request.json
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cursor.execute("INSERT INTO car_models (company_id, name) VALUES (?, ?)", 
                      (data['company_id'], data['name']))
        conn.commit()
        return jsonify({'success': True, 'id': cursor.lastrowid})
    except sqlite3.IntegrityError:
        return jsonify({'success': False, 'error': 'Model already exists'}), 400
    finally:
        conn.close()

@app.route('/api/variant', methods=['POST'])
@app.route('/api/master/variant', methods=['POST'])
def add_variant():
    """Add new car variant."""
    data = request.json
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cursor.execute("INSERT INTO car_variants (model_id, name, year_from, year_to) VALUES (?, ?, ?, ?)", 
                      (data['model_id'], data['name'], data.get('year_from', 2020), data.get('year_to', 2025)))
        conn.commit()
        return jsonify({'success': True, 'id': cursor.lastrowid})
    except sqlite3.IntegrityError:
        return jsonify({'success': False, 'error': 'Variant already exists'}), 400
    finally:
        conn.close()

@app.route('/api/variant/<int:variant_id>', methods=['DELETE'])
def delete_variant(variant_id):
    """Delete a car variant."""
    conn = get_db()
    try:
        conn.execute("DELETE FROM car_variants WHERE id = ?", (variant_id,))
        conn.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()

@app.route('/api/model/<int:model_id>', methods=['DELETE'])
def delete_model(model_id):
    """Delete a car model and its variants."""
    conn = get_db()
    try:
        conn.execute("DELETE FROM car_variants WHERE model_id = ?", (model_id,))
        conn.execute("DELETE FROM car_models WHERE id = ?", (model_id,))
        conn.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()

# ---------- DANGER ZONE APIs ----------

@app.route('/api/estimates/clear-all', methods=['DELETE'])
def clear_all_estimates():
    """Delete all estimates."""
    conn = get_db()
    try:
        conn.execute("DELETE FROM estimate_items")
        conn.execute("DELETE FROM estimate_services")
        conn.execute("DELETE FROM estimates")
        conn.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    finally:
        conn.close()

@app.route('/api/database/reset', methods=['DELETE'])
def reset_database():
    """Reset entire database."""
    conn = get_db()
    try:
        # Delete all data from all tables
        conn.execute("DELETE FROM estimate_items")
        conn.execute("DELETE FROM estimate_services")
        conn.execute("DELETE FROM estimates")
        conn.execute("DELETE FROM car_variants")
        conn.execute("DELETE FROM car_models")
        conn.execute("DELETE FROM car_companies")
        conn.execute("DELETE FROM parts_master")
        conn.execute("DELETE FROM services_master")
        conn.commit()
        conn.close()
        
        # Reinitialize with default data
        init_db()
        
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400


if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)