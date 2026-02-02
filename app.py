import os
import json
import base64
import zipfile
import io
import requests
from flask import Flask, render_template, request, jsonify, send_file
from flask_cors import CORS
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
from openai import OpenAI

from models import db, Restaurant, Wine, Supplier, Distributor

load_dotenv()

app = Flask(__name__)
CORS(app)

# Configuration
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///wine_analyzer.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'pdf', 'txt', 'csv'}

db.init_app(app)

# Initialize OpenAI client
openai_client = None
if os.getenv('OPENAI_API_KEY'):
    openai_client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def parse_wine_list_with_gpt(content, is_image=False, image_data=None):
    """Parse wine list using GPT-4 Vision or GPT-4"""
    if not openai_client:
        return {'error': 'OpenAI API key not configured'}

    system_prompt = """You are a wine list parser. Extract wine information from the provided content.
    Return a JSON array of wines with the following structure:
    [
        {
            "name": "Wine Name with Vintage if available",
            "grape": "Grape variety (e.g., Pinot Noir, Chardonnay, Cabernet Sauvignon)",
            "country": "Country of origin",
            "region": "Wine region",
            "price": "Price as shown"
        }
    ]

    Important:
    - Extract ALL wines from the list
    - If grape variety is not explicitly stated, try to infer it from the wine name or region
    - If information is missing, use null for that field
    - Return ONLY valid JSON, no additional text
    """

    try:
        if is_image and image_data:
            response = openai_client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "Parse this wine list image and extract all wine information:"},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{image_data}"
                                }
                            }
                        ]
                    }
                ],
                max_tokens=4096
            )
        else:
            response = openai_client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"Parse this wine list and extract all wine information:\n\n{content}"}
                ],
                max_tokens=4096
            )

        result = response.choices[0].message.content
        # Clean up the response - remove markdown code blocks if present
        if result.startswith('```'):
            result = result.split('```')[1]
            if result.startswith('json'):
                result = result[4:]
        result = result.strip()

        wines = json.loads(result)
        return {'wines': wines}

    except json.JSONDecodeError as e:
        return {'error': f'Failed to parse wine list: {str(e)}', 'raw': result}
    except Exception as e:
        return {'error': f'Error processing wine list: {str(e)}'}


def lookup_supplier_distributor(wine_name, grape, country, region):
    """Look up supplier and distributor using GPT"""
    if not openai_client:
        return {'supplier': None, 'distributor': None}

    prompt = f"""For the following wine, provide the producer/supplier and a likely US distributor:

    Wine: {wine_name}
    Grape: {grape or 'Unknown'}
    Country: {country or 'Unknown'}
    Region: {region or 'Unknown'}

    Return ONLY a JSON object with this structure:
    {{
        "supplier": "Producer/Winery Name",
        "distributor": "US Distributor Name or null if unknown"
    }}

    If you cannot determine the supplier or distributor, use null for that field.
    Return ONLY valid JSON, no additional text.
    """

    try:
        response = openai_client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "user", "content": prompt}
            ],
            max_tokens=500
        )

        result = response.choices[0].message.content
        # Clean up the response
        if result.startswith('```'):
            result = result.split('```')[1]
            if result.startswith('json'):
                result = result[4:]
        result = result.strip()

        return json.loads(result)

    except Exception as e:
        print(f"Error looking up supplier/distributor: {e}")
        return {'supplier': None, 'distributor': None}


def fetch_url_content(url):
    """Fetch content from a URL"""
    try:
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
        response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()
        return response.text
    except Exception as e:
        return None


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/parse', methods=['POST'])
def parse_wine_list():
    """Parse wine list from various inputs"""
    restaurant_name = request.form.get('restaurant_name', '').strip()
    service_type = request.form.get('service_type', 'bottle')  # 'glass' or 'bottle'

    if not restaurant_name:
        return jsonify({'error': 'Restaurant name is required'}), 400

    wines_data = []

    # Handle file upload
    if 'file' in request.files:
        file = request.files['file']
        if file and file.filename and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)

            # Check if it's an image
            if filename.lower().endswith(('.png', '.jpg', '.jpeg', '.gif')):
                with open(filepath, 'rb') as f:
                    image_data = base64.b64encode(f.read()).decode('utf-8')
                result = parse_wine_list_with_gpt(None, is_image=True, image_data=image_data)
            else:
                with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                result = parse_wine_list_with_gpt(content)

            if 'error' in result:
                return jsonify(result), 400
            wines_data = result.get('wines', [])

    # Handle URL
    elif request.form.get('url'):
        url = request.form.get('url')
        content = fetch_url_content(url)
        if not content:
            return jsonify({'error': 'Failed to fetch URL content'}), 400

        result = parse_wine_list_with_gpt(content)
        if 'error' in result:
            return jsonify(result), 400
        wines_data = result.get('wines', [])

    # Handle pasted text
    elif request.form.get('text'):
        text = request.form.get('text')
        result = parse_wine_list_with_gpt(text)
        if 'error' in result:
            return jsonify(result), 400
        wines_data = result.get('wines', [])

    # Handle image data (base64)
    elif request.form.get('image_data'):
        image_data = request.form.get('image_data')
        # Remove data URL prefix if present
        if ',' in image_data:
            image_data = image_data.split(',')[1]
        result = parse_wine_list_with_gpt(None, is_image=True, image_data=image_data)
        if 'error' in result:
            return jsonify(result), 400
        wines_data = result.get('wines', [])

    else:
        return jsonify({'error': 'No input provided'}), 400

    # Save to database
    restaurant = Restaurant.query.filter_by(name=restaurant_name).first()
    if not restaurant:
        restaurant = Restaurant(name=restaurant_name)
        db.session.add(restaurant)
        db.session.commit()

    saved_wines = []
    for wine_data in wines_data:
        wine = Wine(
            name=wine_data.get('name', 'Unknown'),
            grape=wine_data.get('grape'),
            country=wine_data.get('country'),
            region=wine_data.get('region'),
            price=wine_data.get('price'),
            service_type=service_type,
            restaurant_id=restaurant.id
        )
        db.session.add(wine)
        db.session.commit()
        saved_wines.append(wine.to_dict())

    return jsonify({
        'message': f'Successfully parsed {len(saved_wines)} wines',
        'restaurant': restaurant.to_dict(),
        'wines': saved_wines
    })


@app.route('/api/restaurants', methods=['GET'])
def get_restaurants():
    """Get all restaurants"""
    restaurants = Restaurant.query.all()
    return jsonify([r.to_dict() for r in restaurants])


@app.route('/api/restaurants/<int:restaurant_id>/wines', methods=['GET'])
def get_restaurant_wines(restaurant_id):
    """Get wines for a specific restaurant"""
    service_type = request.args.get('service_type')  # Optional filter

    query = Wine.query.filter_by(restaurant_id=restaurant_id)
    if service_type:
        query = query.filter_by(service_type=service_type)

    wines = query.all()
    return jsonify([w.to_dict() for w in wines])


@app.route('/api/restaurants/<int:restaurant_id>/featured', methods=['GET'])
def get_featured_wines(restaurant_id):
    """Get Pinot Noir and Chardonnay wines for a restaurant"""
    restaurant = Restaurant.query.get_or_404(restaurant_id)

    # Get Pinot Noir wines
    pinot_noir = Wine.query.filter_by(restaurant_id=restaurant_id).filter(
        db.or_(
            Wine.grape.ilike('%pinot noir%'),
            Wine.name.ilike('%pinot noir%')
        )
    ).all()

    # Get Chardonnay wines
    chardonnay = Wine.query.filter_by(restaurant_id=restaurant_id).filter(
        db.or_(
            Wine.grape.ilike('%chardonnay%'),
            Wine.name.ilike('%chardonnay%')
        )
    ).all()

    return jsonify({
        'restaurant': restaurant.to_dict(),
        'pinot_noir': [w.to_dict() for w in pinot_noir],
        'chardonnay': [w.to_dict() for w in chardonnay]
    })


@app.route('/api/wines/<int:wine_id>/supplier-distributor', methods=['GET'])
def get_wine_supplier_distributor(wine_id):
    """Get or lookup supplier and distributor for a wine"""
    wine = Wine.query.get_or_404(wine_id)

    # Check if we already have supplier/distributor
    if wine.supplier_id and wine.distributor_id:
        return jsonify(wine.to_dict())

    # Look up missing information
    lookup_result = lookup_supplier_distributor(
        wine.name, wine.grape, wine.country, wine.region
    )

    # Save supplier if found
    if lookup_result.get('supplier') and not wine.supplier_id:
        supplier = Supplier.query.filter_by(name=lookup_result['supplier']).first()
        if not supplier:
            supplier = Supplier(name=lookup_result['supplier'])
            db.session.add(supplier)
            db.session.commit()
        wine.supplier_id = supplier.id

    # Save distributor if found
    if lookup_result.get('distributor') and not wine.distributor_id:
        distributor = Distributor.query.filter_by(name=lookup_result['distributor']).first()
        if not distributor:
            distributor = Distributor(name=lookup_result['distributor'])
            db.session.add(distributor)
            db.session.commit()
        wine.distributor_id = distributor.id

    db.session.commit()
    return jsonify(wine.to_dict())


@app.route('/api/restaurants/<int:restaurant_id>/wines/with-suppliers', methods=['GET'])
def get_wines_with_suppliers(restaurant_id):
    """Get all wines with supplier/distributor info, looking up if needed"""
    restaurant = Restaurant.query.get_or_404(restaurant_id)
    wines = Wine.query.filter_by(restaurant_id=restaurant_id).all()

    results = []
    for wine in wines:
        # Look up supplier/distributor if missing
        if not wine.supplier_id or not wine.distributor_id:
            lookup_result = lookup_supplier_distributor(
                wine.name, wine.grape, wine.country, wine.region
            )

            if lookup_result.get('supplier') and not wine.supplier_id:
                supplier = Supplier.query.filter_by(name=lookup_result['supplier']).first()
                if not supplier:
                    supplier = Supplier(name=lookup_result['supplier'])
                    db.session.add(supplier)
                    db.session.commit()
                wine.supplier_id = supplier.id

            if lookup_result.get('distributor') and not wine.distributor_id:
                distributor = Distributor.query.filter_by(name=lookup_result['distributor']).first()
                if not distributor:
                    distributor = Distributor(name=lookup_result['distributor'])
                    db.session.add(distributor)
                    db.session.commit()
                wine.distributor_id = distributor.id

            db.session.commit()

        results.append(wine.to_dict())

    return jsonify({
        'restaurant': restaurant.to_dict(),
        'wines': results
    })


@app.route('/api/wines', methods=['GET'])
def get_all_wines():
    """Get all wines across all restaurants"""
    wines = Wine.query.all()
    return jsonify([w.to_dict() for w in wines])


@app.route('/api/wines/<int:wine_id>', methods=['DELETE'])
def delete_wine(wine_id):
    """Delete a wine"""
    wine = Wine.query.get_or_404(wine_id)
    db.session.delete(wine)
    db.session.commit()
    return jsonify({'message': 'Wine deleted successfully'})


@app.route('/api/restaurants/<int:restaurant_id>', methods=['DELETE'])
def delete_restaurant(restaurant_id):
    """Delete a restaurant and all its wines"""
    restaurant = Restaurant.query.get_or_404(restaurant_id)
    db.session.delete(restaurant)
    db.session.commit()
    return jsonify({'message': 'Restaurant deleted successfully'})


@app.route('/download')
def download_app():
    """Download the application as a zip file"""
    memory_file = io.BytesIO()

    # Files to include in the zip
    files_to_include = [
        'app.py',
        'models.py',
        'requirements.txt',
        '.env.example',
        'README.md',
        'templates/index.html',
        'static/css/style.css',
        'static/js/app.js',
    ]

    with zipfile.ZipFile(memory_file, 'w', zipfile.ZIP_DEFLATED) as zf:
        for file_path in files_to_include:
            full_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), file_path)
            if os.path.exists(full_path):
                zf.write(full_path, f'wine-list-analyzer/{file_path}')

        # Add empty uploads directory with .gitkeep
        zf.writestr('wine-list-analyzer/uploads/.gitkeep', '')

    memory_file.seek(0)

    return send_file(
        memory_file,
        mimetype='application/zip',
        as_attachment=True,
        download_name='wine-list-analyzer.zip'
    )


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True, port=5000)
