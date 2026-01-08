from flask import Flask, render_template, request, redirect, url_for, flash,session,jsonify
from db.dbconn import get_conn
from werkzeug.security import generate_password_hash
from uuid import uuid4
import cloudinary
import cloudinary.api
import cloudinary.uploader
import os
import time
import hashlib
import hmac

from dotenv import load_dotenv
load_dotenv()

app = Flask(__name__)
SECRET_KEY = os.getenv("SECRET_KEY")
app.secret_key = SECRET_KEY  # Needed for flash messages

@app.route('/', methods=["GET", "POST"])
def home():
    #session.clear()
    return render_template('Home.html')

@app.route('/register_admin', methods=["GET","POST"])
def register_admin():
    # Get form data
    shop_id = request.form.get("shop_id").strip()
    shop_name = request.form.get("shop_name").strip()
    email = request.form.get("email").strip()
    password = request.form.get("password").strip()
    confirm_password = request.form.get("confirm_password").strip()

    # Validate shop_id length
    if len(shop_id) != 5:
        flash("Shop ID must be exactly 5 characters.", "error")
        return redirect(url_for("home"))

    # Validate password confirmation
    if password != confirm_password:
        flash("Passwords do not match.", "error")
        return redirect(url_for("home"))

    # Hash the password securely
    password_hash = generate_password_hash(password)

    try:
        with get_conn() as conn:
            with conn.cursor() as cur:
                # Check if shop_id already exists
                cur.execute("SELECT COUNT(*) FROM admin WHERE shop_id = %s", (shop_id,))
                exists = cur.fetchone()[0]
                if exists:
                    flash("Shop ID already exists. Please choose a different one.", "error")
                    return redirect(url_for("home"))

                # Insert into DB
                cur.execute(
                    "INSERT INTO admin (shop_id, shop_name, email, password_hash) VALUES (%s, %s, %s, %s)",
                    (shop_id, shop_name, email, password_hash)
                )
                cur.execute(
                    "INSERT INTO admin_status (shop_id, is_active) VALUES (%s, %s)",
                    (shop_id, False)
                )
                cur.execute(
                    "INSERT INTO print_price (shop_id, price_bw_single, price_color_single, price_bw_duplex, price_color_duplex) VALUES (%s, %s, %s, %s, %s)",
                    (shop_id, 5.00, 15.00, 8.00, 25.00)
                )

                conn.commit()

        flash("Admin registered successfully!", "success")
        return "registered successfully"

    except Exception as e:
        flash(f"Error registering admin: {str(e)}", "error")
        return redirect(url_for("home"))

#-----------------------------------------------------------------------------

#Signed Signature generation


# Cloudinary credentials (keep secret)
CLOUD_NAME = os.getenv("CLOUD_NAME")
API_KEY  = os.getenv("API_KEY")
API_SECRET = os.getenv("API_SECRET")

cloudinary.config(
    cloud_name=CLOUD_NAME,
    api_key=API_KEY,
    api_secret=API_SECRET
)




#-------------------------------------------------------------------------
#client side ROutes

from flask import Flask, render_template, session, redirect, url_for, flash
from uuid import uuid4
import psycopg2.extras

@app.route("/upload/<shop_id>", methods=["GET", "POST"])
def upload(shop_id):
    with get_conn() as conn:
        cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
        
        # 1️⃣ Check if the shop exists and admin is active
        cur.execute("""
            SELECT shop_id, is_active 
            FROM admin_status 
            WHERE shop_id = %s
        """, (shop_id,))
        shop = cur.fetchone()
        
        if not shop:
            flash("❌ Invalid Shop ID — please verify your code.", "error")
            return redirect(url_for("home"))
        
        if not shop["is_active"]:
            flash("⚠️ This shop is currently Not accepting Jobs. Please contact the admin.", "error")
            return redirect(url_for("home"))
        
        # 2️⃣ Check if at least one printer is enabled for this shop
        cur.execute("""
            SELECT COUNT(*) 
            FROM printer
            WHERE shop_id = %s AND is_active = TRUE
        """, (shop_id,))
        printer_count = cur.fetchone()[0]
        
        if printer_count == 0:
            flash("🖨️ No printers are currently enabled for this shop.", "error")
            return redirect(url_for("home"))

    # 3️⃣ If all validations pass — generate a session token
    session.clear()
    session['user_token'] = str(uuid4())
    
    return render_template(
        "upload.html",
        shop_id=shop_id,
        user_token=session['user_token']
    )

#-------------------------------------------------------------------
# Cloudinary config


import cloudinary.api # Assuming this is correctly imported and configured

def fetch_files_from_cloudinary(shop_id, user_token):
    """
    Fetch file metadata from Cloudinary for a given shop_id/user_token.
    Ensures ALL file types (image, pdf, docx, xlsx, pptx) are returned.
    """
    folder_prefix = f"config_uploads/{shop_id}/{user_token}/"
    files = []

    # --- LIST OF RESOURCE TYPES TO QUERY ---
    # We must explicitly query 'image' (for images/PDFs/other visual assets)
    # and 'raw' (for DOCX/XLSX/PPTX files).
    resource_types = ["image", "raw"]
    
    for r_type in resource_types:
        try:
            res = cloudinary.api.resources(
                type="upload",
                resource_type=r_type,  # Query by resource type
                prefix=folder_prefix,
                max_results=100,
                context=True  # Fetch context metadata
            )

            for file in res.get("resources", []):
                # 1. Extract pages from context
                context_pages = 1
                if "context" in file and "custom" in file["context"]:
                    # The context key is correctly named 'pages' from the frontend
                    pages_str = file["context"]["custom"].get("pages")
                    if pages_str and pages_str.isdigit():
                        context_pages = int(pages_str)

                # 2. Construct a proper filename (use public_id and format)
                # Ensure filename is properly constructed for the frontend
                filename = file["public_id"].split("/")[-1]
                if file.get("format"):
                     filename += "." + file["format"]
                
                # 3. Append file details
                files.append({
                    "public_id": file["public_id"],
                    # Use the original filename or the reconstructed one
                    "filename": file.get("original_filename") or filename, 
                    "url": file.get("secure_url") or "",
                    "format": file.get("format") or "unknown",
                    "pages": context_pages,
                    "created_at": file.get("created_at") or ""
                })
        
        except Exception as e:
            print(f"Cloudinary fetch error for resource_type='{r_type}':", e)
            # Continue to the next resource type even if one fails


    return files

@app.route("/config/<shop_id>")
def config(shop_id):
    # 1️⃣ Validate session
    user_token = session.get("user_token")
    if not user_token:
        flash("Please log in first.", "error")
        return redirect(url_for("home"))  # Or your login route
    # Immediate check whther the admin is still Open to Print
    with get_conn() as conn:
        cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
        
        # 1️⃣ Check if the shop exists and admin is active
        cur.execute("""
            SELECT shop_id, is_active 
            FROM admin_status 
            WHERE shop_id = %s
        """, (shop_id,))
        shop = cur.fetchone()
        
        if not shop:
            flash("❌ Invalid Shop ID — please verify your code.", "error")
            return redirect(url_for("home"))
        
        if not shop["is_active"]:
            flash("⚠️ This shop is currently Not accepting Jobs. Please contact the admin.", "error")
            return redirect(url_for("home"))
        
        # 2️⃣ Check if at least one printer is enabled for this shop
        cur.execute("""
            SELECT COUNT(*) 
            FROM printer
            WHERE shop_id = %s AND is_active = TRUE
        """, (shop_id,))
        printer_count = cur.fetchone()[0]
        
        if printer_count == 0:
            flash("🖨️ No printers are currently enabled for this shop.", "error")
            return redirect(url_for("home"))

    # 2️⃣ Determine printer capabilities
    with get_conn() as conn:
        cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
        cur.execute("""
            SELECT COUNT(*) 
            FROM printer
            WHERE shop_id = %s AND is_active = TRUE AND color = TRUE
        """, (shop_id,))
        color_count =cur.fetchone()[0]
        cur.execute("""
            SELECT COUNT(*) 
            FROM printer
            WHERE shop_id = %s AND is_active = TRUE AND duplex = TRUE
        """, (shop_id,))
        duplex_count = cur.fetchone()[0]
    # These could come from DB or config
    color_capable = True if color_count>0 else False # Example: check if at least one color printer exists
    duplex_capable = True if duplex_count>0 else False # Example: check if at least one duplex printer exists

    # 3️⃣ Fetch files from Cloudinary
    files = fetch_files_from_cloudinary(shop_id, user_token)
    print(user_token,len(files))
    # 4️⃣ Render config.html with all variables
    return render_template(
        "config.html",
        shop_id=shop_id,
        user_token=user_token,
        color_capable=color_capable,
        duplex_capable=duplex_capable,
        files=files
    )


@app.route("/delete_file", methods=["POST"])
def delete_file():
    try:
        data = request.get_json()
        public_id = data.get("public_id")
        if not public_id:
            return jsonify({"success": False, "message": "Missing public_id"}), 400

        result = cloudinary.uploader.destroy(public_id)
        print("🗑️ Deleted file:", result)
        return jsonify({"success": True, "result": result}), 200
    except Exception as e:
        print("Error deleting file:", e)
        return jsonify({"success": False, "message": str(e)}), 500



#-------------------------------
#    Payment ROute
#-----------------------------------

@app.route('/checkout/<shop_id>', methods=['GET','POST'])
def checkout(shop_id):
    try:
        data = request.get_json()
        print_config = data.get('print_config', [])
        if not print_config:
            return jsonify({"success": False, "message": "No print config received"}), 400

        with get_conn() as conn:
            cur = conn.cursor()

            # 🧾 Fetch print prices for this shop
            cur.execute("""
                SELECT price_bw_single, price_color_single, price_bw_duplex, price_color_duplex
                FROM print_price
                WHERE shop_id = %s
            """, (shop_id,))
            price_row = cur.fetchone()
            if not price_row:
                return jsonify({"success": False, "message": "Shop print prices not found"}), 404

            price_bw_single, price_color_single, price_bw_duplex, price_color_duplex = price_row

            # 💸 Calculate total
            total_amount = 0
            for job in print_config:
                pages = job.get('pages', 1)
                copies = job.get('copies', 1)
                color = job.get('color', False)
                duplex = job.get('duplex', False)

                if color and duplex:
                    rate = price_color_duplex*(pages//2) + ((pages%2)*price_color_single)
                elif color:
                    rate = price_color_single*pages
                elif duplex:
                    rate = price_bw_duplex*(pages//2) + ((pages%2)*price_bw_single)
                else:
                    rate = price_bw_single*pages

                total_amount += rate*copies
            
            

            # 🏦 Fetch UPI details
            cur.execute("""
                SELECT upi_id, holder_name, note
                FROM admin_upi_details
                WHERE shop_id = %s
                ORDER BY updated_at DESC
                LIMIT 1
            """, (shop_id,))
            upi_row = cur.fetchone()
            if not upi_row:
                return jsonify({"success": False, "message": "UPI details not found"}), 404

            upi_id, holder_name, note = upi_row
        res = jsonify({
            "success": True,
            "shop_id": shop_id,
            "amount": round(total_amount, 2),
            "upi": {
                "id": upi_id,
                "name": holder_name,
                "note": note or f"Payment for shop {shop_id}"
            },
            "print_config": print_config
        })
        print(res)
        return res

    except Exception as e:
        print("Error in checkout:", e)
        return jsonify({"success": False, "message": "Server error occurred"}), 500

@app.route('/payment/<shop_id>', methods=['GET'])
def payment(shop_id):
    try:
        return render_template('Payment.html', shop_id=shop_id)
    except Exception as e:
        print("Error in payment route:", e)
        return "Something went wrong loading payment page", 500

@app.route("/finalize_job/<shop_id>", methods=["POST"])
def finalize_job(shop_id):
    try:
        data = request.get_json()
        print(data)
        user_token = session['user_token']
        print_config = data.get("print_config", [])
        amount = data.get("amount")

        if not user_token or not print_config:
            return jsonify({
                "success": False,
                "error": "Missing required fields"
            }), 400

        with get_conn() as conn:
            cur = conn.cursor()

            # ensure job_status exists (parent)
            cur.execute("""
                INSERT INTO job_status (shop_id, user_token, status,price)
                VALUES (%s, %s, 'queued',%s)
                ON CONFLICT (shop_id, user_token)
                DO UPDATE SET status = 'queued', updated_at = NOW()
            """, (shop_id, user_token,amount))

            # insert each file into jobs
            for file in print_config:
                cur.execute("""
                    INSERT INTO jobs (shop_id, user_token, public_id, file_url, color, duplex, copies)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (shop_id, user_token, public_id)
                    DO NOTHING
                """, (
                    shop_id,
                    user_token,
                    file["public_id"],
                    file["url"],
                    file.get("color", False),
                    file.get("duplex", False),
                    file.get("copies", 1)
                ))

            conn.commit()

        # generate a simple job_id for redirect (composite)
        job_id = f"{shop_id}_{user_token}"

        return jsonify({
            "success": True,
            "message": "Jobs successfully saved and queued.",
            "shop_id": shop_id,
            "user_token": user_token,
            "files_saved": len(print_config),
            "amount": amount,
            "job_id": job_id
        }), 200

    except Exception as e:
        print("Finalize job error:", e)
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


@app.route("/job_status/<job_id>")
def job_status(job_id):
    return render_template("job_status.html", job_id=job_id)




if __name__ == "__main__":
    #app.run(host="0.0.0.0", port=5000, debug=True)
    app.run(debug = True)
