from dotenv import load_dotenv
load_dotenv()
import os
from flask import Flask, jsonify, render_template, request, redirect, url_for, flash, session
from werkzeug.security import check_password_hash
from printer_assigner import Printer_Assigner
from db.dbconn import get_conn  # make sure this path is correct
import psycopg2.extras
from utils import sync_printers,convert_decimal_dict,update_shop_status,set_shop_id
from printer_state import PrinterState
from JobQueue import JobQueue

#--------------Hardware logic------------------------------







#--------------------- UI logic----------------------------------------------------
app = Flask(
    __name__,
    template_folder="ui/templates",  # your templates folder
    static_folder="ui/static"        # your static assets
)

app.secret_key = os.getenv("SECRET_KEY")  # 🔒 replace later with an env variable

# ---------------------------------
# Admin Login Page
# ---------------------------------
@app.route("/", methods=['GET', 'POST'])
def admin_login():
    if request.method == "POST":
        shop_id = request.form.get("shop_id")
        password = request.form.get("password")

        if not shop_id or not password:
            flash("Please fill in all fields.", "error")
            return redirect(url_for("admin_login"))

        # Check credentials in DB
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT password_hash, shop_name FROM admin WHERE shop_id = %s", (shop_id,))
            row = cur.fetchone()

        if row and check_password_hash(row[0], password):
            session["shop_id"] = shop_id
            session["shop_name"] = row[1]
            sync_printers(shop_id)
            set_shop_id(shop_id)
            #---------------------
            initialize_backend(shop_id=shop_id)

            return redirect(url_for("dashboard"))
        else:
            flash("Invalid Shop ID or Password.", "error")
            return redirect(url_for("admin_login"))

    return render_template("Login.html")

# ---------------------------------
# Dashboard route (after login)
# ---------------------------------
@app.route("/dashboard")
def dashboard():
    if "shop_id" not in session:
        flash("Please log in first.", "error")
        return redirect(url_for("admin_login"))

    shop_id = session["shop_id"]
    with get_conn() as conn:
        cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)

        # 1️⃣ Fetch admin status
        cur.execute("SELECT is_active FROM admin_status WHERE shop_id = %s", (shop_id,))
        status_row = cur.fetchone()
        is_active = status_row["is_active"] if status_row else False

        # 2️⃣ Fetch price configuration
        cur.execute("""
            SELECT price_bw_single, price_color_single, price_bw_duplex, price_color_duplex 
            FROM print_price 
            WHERE shop_id = %s
        """, (shop_id,))
        price_row = cur.fetchone()
        prices_dict = convert_decimal_dict(price_row) if price_row else {
            "price_bw_single": 5.0,
            "price_color_single": 15.0,
            "price_bw_duplex": 8.0,
            "price_color_duplex": 25.0
        }
        prices_for_template = {
            "bw_oneside": {"label": "B/W One Side", "value": prices_dict.get("price_bw_single", 5.0)},
            "color_oneside": {"label": "Color One Side", "value": prices_dict.get("price_color_single", 15.0)},
            "bw_duplex": {"label": "B/W Duplex", "value": prices_dict.get("price_bw_duplex", 8.0)},
            "color_duplex": {"label": "Color Duplex", "value": prices_dict.get("price_color_duplex", 25.0)},
        }
        # 3️⃣ Fetch printers
        # Active printers (in use)
        cur.execute("""
            SELECT id,printer_name, color, duplex 
            FROM printer
            WHERE shop_id = %s AND is_active = TRUE
        """, (shop_id,))
        active_printers = cur.fetchall()
        #print(active_printers)
        # Printer state initilalization (OPTIONAL)
        active_printer_names = [x[1] for x in active_printers]
        for printer in PRINTER_STATE:
            if printer.name in active_printer_names and not printer.is_active:
                printer.set_active()
            else:
                if printer.is_active:
                    printer.set_inactive()
        print(PRINTER_STATE)
        # Available printers (not active)
        cur.execute("""
            SELECT id,printer_name, color, duplex 
            FROM printer
            WHERE shop_id = %s AND is_active = FALSE
        """, (shop_id,))
        rows = cur.fetchall()
        
        available_printers = [
            {
                "id": row["id"],
                "name": row["printer_name"],
                "color": bool(row["color"]),
                "duplex": bool(row["duplex"])
            } for row in rows
        ]
        #Fetch UPI details
        cur.execute("SELECT upi_id, holder_name, note FROM admin_upi_details WHERE shop_id = %s", (shop_id,))
        row = cur.fetchone()

        if row:
            upi_details = {
                "shop_id": shop_id,
                "upi_id": row["upi_id"],
                "holder_name": row["holder_name"],
                "note": row["note"] or ""
            }
        else:
            upi_details = {
                "shop_id": shop_id,
                "upi_id": "",
                "holder_name": "",
                "note": ""
            }

    return render_template(
    "dashboard.html",
    shop_name=session["shop_name"],
    is_active=is_active,            # Boolean
    prices=prices_for_template,               # Dict with price values
    active_printers=active_printers, 
    upi_details = upi_details,   # Dict with upi details
    available_printers=available_printers  # List of dicts
)

#Upi Details-------------------------------------------------------------------------

@app.route("/update_upi_details", methods=["POST"])
def update_upi_details():
    shop_id = session.get("shop_id")
    if not shop_id:
        return jsonify({"status": "fail", "message": "Session expired. Please log in."}), 403

    # Get values from the form
    holder_name = request.form.get("holder_name", "").strip()
    upi_id = request.form.get("upi_id", "").strip()
    note = request.form.get("note", "").strip()

    # Minimal validation
    if not holder_name or not upi_id:
        return jsonify({"status": "fail", "message": "UPI Holder Name and UPI ID cannot be empty."})

    try:
        with get_conn() as conn:
            cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)

            # Check if a record exists for this shop
            cur.execute("SELECT shop_id FROM admin_upi_details WHERE shop_id = %s", (shop_id,))
            exists = cur.fetchone()

            if exists:
                # Update existing record
                cur.execute("""
                    UPDATE admin_upi_details
                    SET holder_name = %s, upi_id = %s, note = %s
                    WHERE shop_id = %s
                """, (holder_name, upi_id, note, shop_id))
            else:
                # Insert new record
                cur.execute("""
                    INSERT INTO admin_upi_details (shop_id, holder_name, upi_id, note)
                    VALUES (%s, %s, %s, %s)
                """, (shop_id, holder_name, upi_id, note))

            conn.commit()

        return jsonify({"status": "success", "message": "UPI details saved successfully!"})
    except Exception as e:
        print(f"Error updating UPI details: {e}")
        # Ask frontend to reload to sync with DB
        return jsonify({"status": "fail", "message": "Error updating UPI. Reload the page to sync with database."})

#-----------------------------------------------------------------------
# --- Set Active ---
@app.route('/set_active', methods=['POST'])
def set_active():
    shop_id = session.get("shop_id")
    if not shop_id:
        return jsonify({"status": "error", "message": "Not logged in"}), 403
    
    try:
        update_shop_status(shop_id, True)
        return jsonify({"status": "success", "message": "Shop set to accepting jobs"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

# --- Set Inactive ---
@app.route('/set_inactive', methods=['POST'])
def set_inactive():
    shop_id = session.get("shop_id")
    if not shop_id:
        return jsonify({"status": "error", "message": "Not logged in"}), 403
    
    try:
        update_shop_status(shop_id, False)
        return jsonify({"status": "success", "message": "Shop set to not accepting jobs"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500



# ---------------------------------
# Logout Route
# ---------------------------------
@app.route("/logout")
def logout():
    shop_id = session.get("shop_id")
    if shop_id:
        with get_conn() as conn:
            with conn.cursor() as cur:
                # 1️⃣ Mark shop as inactive
                cur.execute("""
                    UPDATE admin_status
                    SET is_active = FALSE, last_updated = CURRENT_TIMESTAMP
                    WHERE shop_id = %s
                """, (shop_id,))

                # 2️⃣ Delete printer records for this shop
                cur.execute("""
                    DELETE FROM printer
                    WHERE shop_id = %s
                """, (shop_id,))

                conn.commit()

    # 3️⃣ Clear session
    shut_down_backend()
    session.clear()
    
    return redirect(url_for("admin_login"))

# ------------------------------------ 
# Additional Routes for Dashboard HTML
# -------------------------------------

@app.route("/refresh_printers")
def refresh_printers():
    shop_id = session.get('shop_id')
    if not shop_id:
        flash("Unauthorized: Please log in again.", "error")
        return redirect(url_for("admin_login"))

    try:
        '''# --- 1️⃣ Get currently connected printers from device ---
        connected_printers = get_connected_printers()  # Should return list of dicts or objects with name, color, duplex
        connected_names = [p['name'] for p in connected_printers]

        with get_conn() as conn:
            cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)

            # --- 2️⃣ Get all printers from DB for this shop ---
            cur.execute("SELECT * FROM printer WHERE shop_id = %s", (shop_id,))
            db_printers = cur.fetchall()
            db_names = [p['printer_name'] for p in db_printers]

            # --- 3️⃣ Remove printers from DB that are no longer connected ---
            to_remove = set(db_names) - set(connected_names)
            if to_remove:
                cur.execute("""
                    DELETE FROM printer 
                    WHERE shop_id = %s AND printer_name = ANY(%s)
                """, (shop_id, list(to_remove)))

            # --- 4️⃣ Add new connected printers that are not in DB ---
            for printer in connected_printers:
                if printer['name'] not in db_names:
                    cur.execute("""
                        INSERT INTO printer (shop_id, printer_name, color, duplex) 
                        VALUES (%s, %s, %s, %s)
                    """, (shop_id, printer['name'], printer.get('color', False), printer.get('duplex', False)))

            conn.commit()
        '''
        sync_printers(shop_id=shop_id)
        PRINTER_STATE.initialize()
        flash("Printers refreshed successfully!", "success")
        return redirect(url_for("dashboard"))

    except psycopg2.Error as e:
        print("Database Error:", e)
        flash("Database error while refreshing printers!", "error")
        return redirect(url_for("dashboard"))

    except Exception as e:
        print("Unexpected Error:", e)
        flash("Unexpected error while refreshing printers!", "error")
        return redirect(url_for("dashboard"))
# ---------------------------------
@app.route("/save_prices", methods=['POST'])
def save_prices():
    # --- 1️⃣ Verify session ---
    shop_id = session.get("shop_id")
    if not shop_id:
        return jsonify({"status": "error", "message": "Unauthorized: Please log in again."}), 401

    try:
        # --- 2️⃣ Convert form data to dict ---
        prices = request.form.to_dict()
        if not prices:
            return jsonify({"status": "error", "message": "No price data received."}), 400

        # --- 3️⃣ Connect to DB ---
        with get_conn() as conn:
            cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
            try:
                price_bw_single = float(prices["bw_oneside"])
                price_color_single = float(prices["color_oneside"])
                price_bw_duplex = float(prices["bw_duplex"])
                price_color_duplex = float(prices["color_duplex"])
            except ValueError:
                return jsonify({
                    "status": "error",
                    "message": f"Invalid data entered!"
                }), 400
            
            cur.execute("""
                UPDATE print_price 
                SET price_bw_single = %s, price_color_single = %s,price_bw_duplex = %s,price_color_duplex = %s
                WHERE shop_id = %s
            """, (price_bw_single,price_color_single,price_bw_duplex,price_color_duplex,shop_id))
            if cur.rowcount == 0:
                return jsonify({
                    "status": "error",
                    "message": f"No record found for shop ID: {shop_id}"
                }), 404

            conn.commit()

        # --- 5️⃣ Success response ---
        return jsonify({
            "status": "success",
            "message": "Prices updated successfully!"
        })

    except psycopg2.Error as e:
        print("Database Error:", e)
        return jsonify({
            "status": "error",
            "message": "Database error occurred. Please try again later."
        }), 500

    except Exception as e:
        print("Unexpected Error:", e)
        return jsonify({
            "status": "error",
            "message": "An unexpected error occurred. Please try again."
        }), 500
        return redirect(url_for('dashboard'))
@app.route("/save_printers", methods=['POST'])
def save_printers():
    # --- 1️⃣ Verify session ---
    shop_id = session.get("shop_id")
    if not shop_id:
        return jsonify({"status": "error", "message": "Unauthorized: Please log in again."}), 401

    try:
        # --- 2️⃣ Parse JSON payload ---
        data = request.get_json()
        if not data or ("using" not in data and "available" not in data):
            return jsonify({"status": "error", "message": "No printer data received."}), 400

        using_printers = data.get("using", [])
        avialable_printers = data.get('available',[])
        # --- 3️⃣ Connect to DB ---
        with get_conn() as conn:
            cur = conn.cursor()

            # --- 4️⃣ Deactivate all printers for this shop first ---
            cur.execute("""
                UPDATE printer 
                SET is_active = FALSE 
                WHERE shop_id = %s
            """, (shop_id,))
            #print(using_printers)
            
            # --- 5️⃣ Activate only the 'using' printers ---
            if using_printers:
                cur.execute("""
                    UPDATE printer 
                    SET is_active = TRUE 
                    WHERE shop_id = %s AND printer_name = ANY(%s)
                """, (shop_id, using_printers))

            conn.commit()
            for printer in PRINTER_STATE:
                if printer.name in using_printers and not printer.is_active:
                    printer.set_active()
                else:
                    if printer.is_active:
                        printer.set_inactive()
            #print(printer_state)


        # --- 6️⃣ Success response ---
        return jsonify({
            "status": "success",
            "message": f"{len(using_printers)} printer(s) activated successfully."
        })

    except psycopg2.Error as e:
        print("Database Error:", e)
        return jsonify({
            "status": "error",
            "message": "Database error occurred. Please try again later."
        }), 500

@app.route("/toggle_jobs", methods=['POST'])
def toggle_jobs():
    # Placeholder for toggle state logic
    return '', 204
from  job_fetcher import JobFetcherThread
# ---------------------------------
# Run app locally (for desktop)
# ---------------------------------
PRINTER_STATE = None
JOB_QUEUE = None
ASSIGNER_THREAD = None
JOB_FETCHER = None

def shut_down_backend():
    global JOB_QUEUE, PRINTER_STATE, ASSIGNER_THREAD, JOB_FETCHER
    JOB_FETCHER.stop()
    JOB_FETCHER.join(timeout=2)
    ASSIGNER_THREAD.stop()
    ASSIGNER_THREAD.join(timeout=2)
    for printer in PRINTER_STATE:
        if printer.is_active:
            printer.set_inactive()
    print("BACKEND ShutDown!!")

def initialize_backend(shop_id):
    global JOB_QUEUE, PRINTER_STATE, ASSIGNER_THREAD, JOB_FETCHER
    JOB_QUEUE = JobQueue()
    PRINTER_STATE = PrinterState()
    JOB_FETCHER = JobFetcherThread(shop_id, JOB_QUEUE)
    ASSIGNER_THREAD = Printer_Assigner(JOB_QUEUE, PRINTER_STATE)
    JOB_FETCHER.start()
    ASSIGNER_THREAD.start()

if __name__ == "__main__":
    print('Hello')
    app.run(debug = True)