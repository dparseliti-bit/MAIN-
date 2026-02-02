# Wine List Analyzer

A web application for analyzing restaurant wine lists, extracting wine information, and looking up supplier/distributor details.

## Features

- **Multiple Input Methods**: Upload images, files (txt, csv, pdf), enter URLs, or paste wine lists directly
- **Wine Data Extraction**: Automatically parses wine name, grape variety, country, region, and price using GPT-4 Vision
- **Service Type Tracking**: Separate tracking for wines by the glass and by the bottle
- **Featured Wines View**: Quick access to Pinot Noir and Chardonnay wines for any restaurant
- **Supplier/Distributor Lookup**: Automatically looks up and stores supplier/producer and distributor information using ChatGPT
- **Database Storage**: All wine and restaurant information is stored in SQLite for future reference

## Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd MAIN-
```

2. Create a virtual environment and activate it:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Set up your environment variables:
```bash
cp .env.example .env
# Edit .env and add your OpenAI API key
```

5. Run the application:
```bash
python app.py
```

6. Open your browser and navigate to `http://localhost:5000`

## Usage

### Tab 1: Upload Wine List
1. Enter the restaurant name
2. Select whether the wines are "By the Glass" or "By the Bottle"
3. Upload a wine list via one of four methods:
   - Upload an image (photo of a wine list)
   - Upload a file (txt, csv, pdf)
   - Enter a URL to a wine list page
   - Paste wine list text directly
4. Click "Analyze Wine List" to process

### Tab 2: Pinot Noir & Chardonnay
1. Select a restaurant from the dropdown
2. Click "Load Featured Wines"
3. View all Pinot Noir and Chardonnay wines from that restaurant's list

### Tab 3: Full List with Suppliers
1. Select a restaurant from the dropdown
2. Click "Load Full List with Suppliers"
3. View the complete wine list with supplier/producer and distributor information
4. Note: If supplier/distributor info is not in the database, it will be looked up via ChatGPT

## API Endpoints

- `POST /api/parse` - Parse a wine list and save to database
- `GET /api/restaurants` - Get all restaurants
- `GET /api/restaurants/<id>/wines` - Get wines for a restaurant
- `GET /api/restaurants/<id>/featured` - Get Pinot Noir and Chardonnay wines
- `GET /api/restaurants/<id>/wines/with-suppliers` - Get wines with supplier/distributor info
- `DELETE /api/wines/<id>` - Delete a wine
- `DELETE /api/restaurants/<id>` - Delete a restaurant and all its wines

## Tech Stack

- **Backend**: Python, Flask
- **Database**: SQLite with SQLAlchemy ORM
- **Frontend**: HTML, CSS, JavaScript
- **AI Integration**: OpenAI GPT-4 Vision for parsing, GPT-4 for supplier lookup

## Environment Variables

| Variable | Description |
|----------|-------------|
| `OPENAI_API_KEY` | Your OpenAI API key (required for parsing and supplier lookup) |

## Database Schema

- **restaurants**: id, name, created_at
- **wines**: id, name, grape, country, region, price, service_type, restaurant_id, supplier_id, distributor_id
- **suppliers**: id, name, created_at
- **distributors**: id, name, created_at
