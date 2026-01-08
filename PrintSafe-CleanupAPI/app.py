
from dotenv import load_dotenv
load_dotenv()


import os
import cloudinary
import cloudinary.api
from flask import Flask, request, jsonify
from dbconn import get_conn

app = Flask(__name__)
app.config["PROPAGATE_EXCEPTIONS"] = True


# ---------- CLOUDINARY CONFIG ----------
cloudinary.config(
    cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME"),
    api_key=os.getenv("CLOUDINARY_API_KEY"),
    api_secret=os.getenv("CLOUDINARY_API_SECRET"),
    secure=True
)


# ---------- HEALTH CHECK ----------
@app.route("/")
def keep_alive():
    return "PrintSafe Cleanup API is Awake!", 200


# ---------- CLEANUP API ----------
@app.route("/api/cleanup_batch", methods=["POST"])
def cleanup_batch():
    try:
        data = request.get_json(force=True)

        shop_id = data.get("shop_id")
        user_token = data.get("user_token")
        #status = data.get("status", "COMPLETED")

        if not shop_id or not user_token:
            return jsonify({"error": "shop_id and user_token are required"}), 400

        log = {
            "cloudinary": "skipped",
            "db_update": "pending",
            "db_delete": "pending"
        }

        # ---------- 1. CLOUDINARY CLEANUP ----------
        folder_path = f"config_uploads/{shop_id}/{user_token}"

        try:
            cloudinary.api.delete_resources_by_prefix(folder_path)
            # delete raw files (docx)
            cloudinary.api.delete_resources_by_prefix(
                folder_path,
                resource_type="raw"
            )

            cloudinary.api.delete_folder(folder_path)
            log["cloudinary"] = "success"
        except Exception as e:
            # 404s are acceptable here
            log["cloudinary"] = f"warning: {str(e)}"

        # ---------- 2. DATABASE CLEANUP ----------
        with get_conn() as conn:
            cur = conn.cursor()

            # Update job status
            '''cur.execute(
                """
                UPDATE job_status
                SET status = %s
                WHERE shop_id = %s AND user_token = %s
                """,
                (status, shop_id, user_token)
            )'''

            # Delete active jobs
            cur.execute(
                """
                DELETE FROM jobs
                WHERE shop_id = %s AND user_token = %s
                """,
                (shop_id, user_token)
            )

            conn.commit()
            cur.close()

            log["db_update"] = "success"
            log["db_delete"] = "success"

        return jsonify({
            "result": "CLEANUP_DONE",
            "shop_id": shop_id,
            "user_token": user_token,
            "details": log
        }), 200

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    app.run(debug=True)
