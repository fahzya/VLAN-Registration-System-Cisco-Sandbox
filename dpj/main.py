from flask import Flask, request, jsonify, render_template
from datetime import datetime, timedelta
import uuid

# Import class NetworkDevice dari index.py yang sudah kamu punya
from index import NetworkDevice

app = Flask(__name__)

# Konfigurasi device Cisco Sandbox (sama seperti di index.py)
DEVICE_CONFIG = {
    "device_type": "cisco_nxos",
    "host": "sbx-nxos-mgmt.cisco.com",  # TANPA https://
    "username": "admin",
    "password": "Admin_1234!",
    "port": 22,                       # atau 22 kalau di sandbox tertulis 22
    "timeout": 30,
    "session_log": "session.log",
}



# ====== MODEL DALAM MEMORY ======
class VlanRegistration:
    """
    Data peminjaman VLAN oleh mahasiswa:
    - name, nim
    - vlan_id, vlan_name
    - created_at
    - expires_at (bonus: VLAN auto-hilang setelah beberapa menit)
    """
    def __init__(self, name, nim, vlan_id, vlan_name, ttl_minutes=10):
        self.id = str(uuid.uuid4())
        self.name = name
        self.nim = nim
        self.vlan_id = str(vlan_id)
        self.vlan_name = vlan_name
        self.created_at = datetime.utcnow().isoformat()
        self.ttl_minutes = int(ttl_minutes)
        self.expires_at = (
            datetime.utcnow() + timedelta(minutes=self.ttl_minutes)
        ).isoformat()

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "nim": self.nim,
            "vlan_id": self.vlan_id,
            "vlan_name": self.vlan_name,
            "ttl_minutes": self.ttl_minutes,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
        }

    def is_expired(self):
        try:
            return datetime.utcnow() >= datetime.fromisoformat(self.expires_at)
        except Exception:
            return False


# "Database" sederhana di memory
registrations: list[VlanRegistration] = []


# ====== HELPER ======
def validate_payload(data, required_fields=None):
    if required_fields is None:
        required_fields = []

    errors = []

    # Cek field wajib
    for f in required_fields:
        if f not in data or not str(data[f]).strip():
            errors.append(f"{f} is required")

    # Validasi NIM (opsional: minimal check numeric)
    if "nim" in data and data["nim"]:
        if not str(data["nim"]).isdigit():
            errors.append("nim must be numeric")

    # Validasi VLAN ID
    if "vlan_id" in data and data["vlan_id"]:
        try:
            vid = int(data["vlan_id"])
            if not (1 <= vid <= 4094):
                errors.append("vlan_id must be between 1-4094")
        except ValueError:
            errors.append("vlan_id must be numeric")

    # TTL minutes optional tapi kalau ada harus angka > 0
    if "ttl_minutes" in data and data["ttl_minutes"] not in (None, ""):
        try:
            ttl = int(data["ttl_minutes"])
            if ttl <= 0:
                errors.append("ttl_minutes must be > 0")
        except ValueError:
            errors.append("ttl_minutes must be a number")

    return errors


def find_registration(reg_id: str) -> VlanRegistration | None:
    return next((r for r in registrations if r.id == reg_id), None)


def cleanup_expired_vlan():
    """
    BONUS: cek registration yang sudah expired.
    Jika expired:
      - coba hapus VLAN di Cisco
      - hapus dari list registration
    Fungsi ini dipanggil setiap GET list supaya efek "setelah beberapa menit hilang" terasa.
    """
    global registrations
    now = datetime.utcnow()
    still_active = []

    # Satu koneksi saja biar efisien
    device = None
    device_ctx = None

    for reg in registrations:
        try:
            expires_at = datetime.fromisoformat(reg.expires_at)
        except Exception:
            still_active.append(reg)
            continue

        if now >= expires_at:
            # VLAN expired → coba hapus di Cisco
            try:
                if device is None:
                    device_ctx = NetworkDevice(DEVICE_CONFIG)
                    device_ctx.__enter__()
                    device = device_ctx
                device.delete_vlan(reg.vlan_id)
            except Exception as e:
                print(f"[WARN] gagal hapus VLAN {reg.vlan_id} saat cleanup: {e}")
            # tidak dimasukkan ke still_active (dihilangkan)
        else:
            still_active.append(reg)

    # Tutup koneksi kalau sempat dibuka
    if device_ctx is not None:
        device_ctx.__exit__(None, None, None)

    registrations = still_active


# ====== ROUTE FRONTEND ======

@app.route("/")
def form_page():
    # Halaman pertama: cuma form
    return render_template("index.html")   # ini nanti isinya FORM SAJA

@app.route("/registrations")
def registrations_page():
    # Halaman kedua: tabel + action
    return render_template("registrations.html")


# ====== API ENDPOINTS ======

@app.route("/api/health", methods=["GET"])
def health():
    cleanup_expired_vlan()
    return jsonify(
        {
            "status": "ok",
            "sandbox_host": DEVICE_CONFIG["host"],
            "total_registrations": len(registrations),
            "timestamp": datetime.utcnow().isoformat(),
        }
    )


# CREATE
@app.route("/api/registrations", methods=["POST"])
def create_registration():
    data = request.get_json() or {}

    errors = validate_payload(
        data, required_fields=["name", "nim", "vlan_id", "vlan_name"]
    )
    if errors:
        return jsonify({"errors": errors}), 400

    # TTL default 10 menit jika tidak diisi
    ttl = data.get("ttl_minutes", 10)

    # Pertama, kirim perintah ke Cisco Sandbox untuk create VLAN
    try:
        with NetworkDevice(DEVICE_CONFIG) as device:
            ok = device.create_vlan(str(data["vlan_id"]), data["vlan_name"])
            if not ok:
                return (
                    jsonify({"error": "Failed to create VLAN on Cisco device"}),
                    500,
                )
    except Exception as e:
        return (
            jsonify({"error": f"Connection to Cisco Sandbox failed: {str(e)}"}),
            500,
        )

    # Kalau VLAN berhasil dibuat di device → simpan di memory
    reg = VlanRegistration(
        name=data["name"],
        nim=data["nim"],
        vlan_id=data["vlan_id"],
        vlan_name=data["vlan_name"],
        ttl_minutes=ttl,
    )
    registrations.append(reg)

    return (
        jsonify(
            {
                "message": "Registration & VLAN created successfully",
                "data": reg.to_dict(),
            }
        ),
        201,
    )


# READ (ALL)
@app.route("/api/registrations", methods=["GET"])
def get_all_registrations():
    cleanup_expired_vlan()  # auto-hapus yang expired
    return jsonify(
        {
            "total": len(registrations),
            "items": [r.to_dict() for r in registrations],
        }
    )


# READ (SINGLE)
@app.route("/api/registrations/<string:reg_id>", methods=["GET"])
def get_registration(reg_id):
    cleanup_expired_vlan()
    reg = find_registration(reg_id)
    if not reg:
        return jsonify({"error": "registration not found"}), 404
    return jsonify({"data": reg.to_dict()})


# UPDATE
@app.route("/api/registrations/<string:reg_id>", methods=["PUT"])
def update_registration(reg_id):
    reg = find_registration(reg_id)
    if not reg:
        return jsonify({"error": "registration not found"}), 404

    data = request.get_json() or {}

    # validasi field yang dikirim
    errors = validate_payload(data, required_fields=[])
    if errors:
        return jsonify({"errors": errors}), 400

    # Update data nama & NIM lokal
    if "name" in data and data["name"]:
        reg.name = data["name"]
    if "nim" in data and data["nim"]:
        reg.nim = data["nim"]

    # Kalau VLAN name berubah → update di Cisco
    if "vlan_name" in data and data["vlan_name"] and data["vlan_name"] != reg.vlan_name:
        try:
            with NetworkDevice(DEVICE_CONFIG) as device:
                ok = device.update_vlan(reg.vlan_id, data["vlan_name"])
                if not ok:
                    return (
                        jsonify({"error": "Failed to update VLAN on Cisco device"}),
                        500,
                    )
            reg.vlan_name = data["vlan_name"]
        except Exception as e:
            return (
                jsonify({"error": f"Connection to Cisco Sandbox failed: {str(e)}"}),
                500,
            )

    # Optional: update TTL
    if "ttl_minutes" in data and data["ttl_minutes"]:
        try:
            ttl = int(data["ttl_minutes"])
            reg.ttl_minutes = ttl
            reg.expires_at = (
                datetime.utcnow() + timedelta(minutes=ttl)
            ).isoformat()
        except ValueError:
            pass

    return jsonify(
        {
            "message": "Registration updated successfully",
            "data": reg.to_dict(),
        }
    )


# DELETE
@app.route("/api/registrations/<string:reg_id>", methods=["DELETE"])
def delete_registration(reg_id):
    reg = find_registration(reg_id)
    if not reg:
        return jsonify({"error": "registration not found"}), 404

    # Hapus VLAN di Cisco dulu
    try:
        with NetworkDevice(DEVICE_CONFIG) as device:
            device.delete_vlan(reg.vlan_id)
    except Exception as e:
        return (
            jsonify({"error": f"Failed to delete VLAN on Cisco device: {str(e)}"}),
            500,
        )

    # Hapus dari memory
    registrations.remove(reg)

    return jsonify({"message": "Registration & VLAN deleted successfully"})


# BONUS: lihat VLAN langsung dari Cisco
@app.route("/api/vlans/device", methods=["GET"])
def get_vlans_from_device():
    try:
        with NetworkDevice(DEVICE_CONFIG) as device:
            output = device.show_all_vlans()
        return jsonify({"raw_output": output})
    except Exception as e:
        return (
            jsonify({"error": f"Failed to get VLANs from device: {str(e)}"}),
            500,
        )


if __name__ == "__main__":
    # Jalankan Flask di port 8000 biar konsisten dengan script test sebelumnya
    app.run(debug=True, host="0.0.0.0", port=8000)
