import sqlite3
import json
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import sys
import traceback

DB_PATH = "inventory.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS inventory (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        category TEXT NOT NULL,
        quantity INTEGER NOT NULL DEFAULT 0,
        unit_price REAL NOT NULL DEFAULT 0.0,
        supplier TEXT,
        sku TEXT UNIQUE,
        low_stock_threshold INTEGER DEFAULT 10,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        item_id INTEGER,
        action TEXT,
        quantity_change INTEGER,
        note TEXT,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(item_id) REFERENCES inventory(id)
    )''')
    # Seed data
    c.execute("SELECT COUNT(*) FROM inventory")
    if c.fetchone()[0] == 0:
        items = [
            ("Laptop Pro 15", "Electronics", 45, 1299.99, "TechSupply Co", "LAP-001", 5),
            ("Wireless Mouse", "Electronics", 120, 29.99, "TechSupply Co", "MOU-002", 20),
            ("Office Chair", "Furniture", 18, 349.99, "FurniturePlus", "CHR-003", 5),
            ("A4 Paper Ream", "Stationery", 8, 12.99, "PaperWorld", "PAP-004", 15),
            ("USB-C Hub", "Electronics", 67, 49.99, "TechSupply Co", "HUB-005", 10),
            ("Standing Desk", "Furniture", 12, 599.99, "FurniturePlus", "DSK-006", 3),
            ("Notebook Set", "Stationery", 200, 5.99, "PaperWorld", "NTB-007", 30),
            ("Monitor 27\"", "Electronics", 32, 449.99, "TechSupply Co", "MON-008", 5),
        ]
        c.executemany("INSERT INTO inventory (name, category, quantity, unit_price, supplier, sku, low_stock_threshold) VALUES (?,?,?,?,?,?,?)", items)
    conn.commit()
    conn.close()

def get_all_items():
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute("SELECT * FROM inventory ORDER BY id DESC")
        rows = [dict(r) for r in c.fetchall()]
        conn.close()
        return rows
    except Exception as e:
        print(f"Error in get_all_items: {e}")
        return []

def add_item(data):
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("""INSERT INTO inventory (name, category, quantity, unit_price, supplier, sku, low_stock_threshold)
                     VALUES (?,?,?,?,?,?,?)""",
                  (data['name'], data['category'], int(data['quantity']),
                   float(data['unit_price']), data.get('supplier', ''),
                   data.get('sku', ''), int(data.get('low_stock_threshold', 10))))
        item_id = c.lastrowid
        c.execute("INSERT INTO transactions (item_id, action, quantity_change, note) VALUES (?,?,?,?)",
                  (item_id, 'ADD', int(data['quantity']), 'Item created'))
        conn.commit()
        conn.close()
        return item_id
    except Exception as e:
        print(f"Error in add_item: {e}")
        raise

def update_item(item_id, data):
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("""UPDATE inventory SET name=?, category=?, quantity=?, unit_price=?,
                     supplier=?, sku=?, low_stock_threshold=?, updated_at=CURRENT_TIMESTAMP
                     WHERE id=?""",
                  (data['name'], data['category'], int(data['quantity']),
                   float(data['unit_price']), data.get('supplier', ''),
                   data.get('sku', ''), int(data.get('low_stock_threshold', 10)), item_id))
        c.execute("INSERT INTO transactions (item_id, action, quantity_change, note) VALUES (?,?,?,?)",
                  (item_id, 'UPDATE', int(data['quantity']), data.get('note', 'Updated')))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Error in update_item: {e}")
        raise

def delete_item(item_id):
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        # First delete related transactions
        c.execute("DELETE FROM transactions WHERE item_id=?", (item_id,))
        # Then delete the item
        c.execute("DELETE FROM inventory WHERE id=?", (item_id,))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Error in delete_item: {e}")
        raise

def get_stats():
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT COUNT(*), SUM(quantity), SUM(quantity*unit_price) FROM inventory")
        result = c.fetchone()
        total_items = result[0] if result[0] is not None else 0
        total_qty = result[1] if result[1] is not None else 0
        total_value = result[2] if result[2] is not None else 0.0
        
        c.execute("SELECT COUNT(*) FROM inventory WHERE quantity <= low_stock_threshold")
        low_stock = c.fetchone()[0] or 0
        
        c.execute("SELECT category, COUNT(*), SUM(quantity*unit_price) FROM inventory GROUP BY category")
        by_cat = []
        for r in c.fetchall():
            by_cat.append({
                "category": r[0], 
                "count": r[1], 
                "value": float(r[2]) if r[2] is not None else 0.0
            })
        
        conn.close()
        return {
            "total_items": total_items, 
            "total_qty": total_qty,
            "total_value": round(total_value, 2), 
            "low_stock": low_stock,
            "by_category": by_cat
        }
    except Exception as e:
        print(f"Error in get_stats: {e}")
        return {
            "total_items": 0, 
            "total_qty": 0,
            "total_value": 0.0, 
            "low_stock": 0,
            "by_category": []
        }

class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args): 
        pass

    def send_json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Content-Length', len(body))
        self.end_headers()
        self.wfile.write(body)

    def send_error_json(self, message, status=400):
        self.send_json({'error': message}, status)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def do_GET(self):
        try:
            parsed_path = urlparse(self.path)
            path = parsed_path.path
            
            if path == '/items':
                self.send_json(get_all_items())
            elif path == '/stats':
                self.send_json(get_stats())
            else:
                self.send_error_json('Not found', 404)
        except Exception as e:
            print(f"GET Error: {traceback.format_exc()}")
            self.send_error_json(f'Server error: {str(e)}', 500)

    def do_POST(self):
        try:
            length = int(self.headers.get('Content-Length', 0))
            if length == 0:
                self.send_error_json('Empty request body', 400)
                return
                
            body = self.rfile.read(length)
            data = json.loads(body.decode('utf-8'))
            
            # Validate required fields
            required_fields = ['name', 'category', 'quantity', 'unit_price']
            for field in required_fields:
                if field not in data:
                    self.send_error_json(f'Missing required field: {field}', 400)
                    return
            
            item_id = add_item(data)
            self.send_json({'success': True, 'id': item_id}, 201)
        except json.JSONDecodeError:
            self.send_error_json('Invalid JSON', 400)
        except Exception as e:
            print(f"POST Error: {traceback.format_exc()}")
            self.send_error_json(f'Server error: {str(e)}', 500)

    def do_PUT(self):
        try:
            parsed_path = urlparse(self.path)
            path = parsed_path.path
            
            # Extract item_id from path (expected format: /items/123)
            parts = path.split('/')
            if len(parts) != 3 or parts[1] != 'items':
                self.send_error_json('Invalid URL format. Use /items/{id}', 400)
                return
                
            item_id = int(parts[2])
            
            length = int(self.headers.get('Content-Length', 0))
            if length == 0:
                self.send_error_json('Empty request body', 400)
                return
                
            body = self.rfile.read(length)
            data = json.loads(body.decode('utf-8'))
            
            update_item(item_id, data)
            self.send_json({'success': True})
        except json.JSONDecodeError:
            self.send_error_json('Invalid JSON', 400)
        except ValueError:
            self.send_error_json('Invalid item ID', 400)
        except Exception as e:
            print(f"PUT Error: {traceback.format_exc()}")
            self.send_error_json(f'Server error: {str(e)}', 500)

    def do_DELETE(self):
        try:
            parsed_path = urlparse(self.path)
            path = parsed_path.path
            
            # Extract item_id from path (expected format: /items/123)
            parts = path.split('/')
            if len(parts) != 3 or parts[1] != 'items':
                self.send_error_json('Invalid URL format. Use /items/{id}', 400)
                return
                
            item_id = int(parts[2])
            delete_item(item_id)
            self.send_json({'success': True})
        except ValueError:
            self.send_error_json('Invalid item ID', 400)
        except Exception as e:
            print(f"DELETE Error: {traceback.format_exc()}")
            self.send_error_json(f'Server error: {str(e)}', 500)

if __name__ == '__main__':
    try:
        init_db()
        port = 8765
        server = HTTPServer(('localhost', port), Handler)
        print(f"Inventory Management API Server running on port {port}")
        print(f"Endpoints:")
        print(f"  GET    /items  - List all items")
        print(f"  GET    /stats  - Get inventory statistics")
        print(f"  POST   /items  - Add new item")
        print(f"  PUT    /items/{{id}} - Update item")
        print(f"  DELETE /items/{{id}} - Delete item")
        print(f"\nServer running at http://localhost:{port}")
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer shutting down...")
        sys.exit(0)
    except Exception as e:
        print(f"Failed to start server: {e}")
        sys.exit(1)