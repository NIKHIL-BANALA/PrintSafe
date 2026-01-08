import psycopg2.extras
import win32print  # for fetching printers on Windows
from db.dbconn import get_conn  # make sure this path is correct


# --- 1️⃣ FETCH CONNECTED PRINTERS FROM SYSTEM ---
import win32print
import psycopg2
from psycopg2.extras import RealDictCursor

# Fetch all connected printers from the system
import win32print

def get_connected_printers():
    printers = []
    for printer in win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS):
        printer_name = printer[2]  # Name of the printer
        hprinter = win32print.OpenPrinter(printer_name)
        try:
            # Get printer properties
            properties = win32print.GetPrinter(hprinter, 2)
            capabilities = properties['pDevMode']
            #print(capabilities.Color,capabilities.Duplex)
            color = True if capabilities.Color == 2 else False
            duplex = True if capabilities.Duplex>1 else False
        except Exception:
            color = False
            duplex = False
        finally:
            win32print.ClosePrinter(hprinter)

        printers.append({
            "name": printer_name,
            "color": color,
            "duplex": duplex
        })
    return printers



# Sync the connected printers with DB (add missing ones, remove disconnected)


def sync_printers(shop_id):
    """
    Syncs currently connected printers with the DB for a given shop.
    Inserts new printers, updates capabilities, and removes disconnected ones.
    Returns all printers for the shop.
    """
    connected_printers = get_connected_printers()
    connected_names = {p['name'] for p in connected_printers}

    with get_conn() as conn:
        cur = conn.cursor()

        # Insert or update
        for printer in connected_printers:
            cur.execute("""
                INSERT INTO printer (shop_id, printer_name, color, duplex, is_active)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (shop_id, printer_name) DO UPDATE SET
                    color = EXCLUDED.color,
                    duplex = EXCLUDED.duplex
            """, (shop_id, printer['name'], printer['color'], printer['duplex'], False))

        # Remove printers no longer connected
        if connected_names:
            cur.execute("""
                DELETE FROM printer
                WHERE shop_id = %s AND printer_name NOT IN %s
            """, (shop_id, tuple(connected_names)))
        else:
            # No printers connected at all → delete all for this shop
            cur.execute("""
                DELETE FROM printer
                WHERE shop_id = %s
            """, (shop_id,))

        conn.commit()

        # Fetch all printers for this shop
        cur.execute("""
            SELECT printer_name, color, duplex, is_active
            FROM printer
            WHERE shop_id = %s
        """, (shop_id,))
        all_printers = cur.fetchall()

    # Convert to list of dicts
    printer_list = [
        {"name": row[0], "color": row[1], "duplex": row[2], "is_active": row[3]}
        for row in all_printers
    ]
    return printer_list



# --- 3️⃣ CONVERT DECIMAL VALUES TO FLOATS ---
def convert_decimal_dict(row):
    """
    Converts psycopg2 DictRow or dict with Decimal values into float-based dict.
    """
    if not row:
        return {}
    return {k: float(v) if v is not None else 0.0 for k, v in dict(row).items()}


# --- 4️⃣ UPDATE SHOP STATUS ---
def update_shop_status(shop_id, status):
    """
    Updates the shop's active status (Accept Jobs toggle).
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO admin_status (shop_id, is_active)
                VALUES (%s, %s)
                ON CONFLICT (shop_id)
                DO UPDATE SET is_active = EXCLUDED.is_active
            """, (shop_id, status))
        conn.commit()


# --- 5️⃣ REFRESH PRINTER LIST (OPTIONAL) ---
def refresh_printers(shop_id):
    """
    Re-fetch connected printers and resync them to DB.
    Returns the updated list of printers.
    """
    printers = get_connected_printers()
    sync_printers(shop_id)
    return printers


ACTIVE_PRINTERS = []  # 🌍 Global list

def update_active_printer_list(shop_id):
    """
    Fetches all active printers for a given shop_id from DB
    and updates the global ACTIVE_PRINTERS list.
    """
    global ACTIVE_PRINTERS
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT printer_name 
                FROM printer 
                WHERE shop_id = %s AND is_active = TRUE
            """, (shop_id,))
            rows = cur.fetchall()
            ACTIVE_PRINTERS = [r[0] for r in rows]
    return ACTIVE_PRINTERS

_GLOBAL_SHOP_ID = None  # Internal variable

def set_shop_id(shop_id):
    global _GLOBAL_SHOP_ID
    _GLOBAL_SHOP_ID = shop_id

def get_shop_id():
    return _GLOBAL_SHOP_ID