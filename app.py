
import os, base64, mimetypes, hmac, hashlib
from datetime import datetime
from pathlib import Path
from functools import wraps

import requests
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

load_dotenv()

print("MARKET URL:", os.getenv("MARKET_API_URL"))
print("MARKET KEY LOADED:", bool(os.getenv("MARKET_API_KEY")))

BASE = Path(__file__).resolve().parent
UPLOAD_DIR = BASE / "uploads"
INSTANCE_DIR = BASE / "instance"
UPLOAD_DIR.mkdir(exist_ok=True)
INSTANCE_DIR.mkdir(exist_ok=True)

app = Flask(__name__)

@app.template_filter("from_json")
def from_json(value):
    import json
    try:
        return json.loads(value)
    except Exception:
        return None

app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "change-this")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + str(INSTANCE_DIR / "krishibandhu.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024

db = SQLAlchemy(app)
ALLOWED = {"png", "jpg", "jpeg", "webp"}


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    role = db.Column(db.String(20), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    phone = db.Column(db.String(30))
    language = db.Column(db.String(5), default="en")
    location = db.Column(db.String(160))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class FarmerProfile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), unique=True, nullable=False)
    crop = db.Column(db.String(100))
    farm_size = db.Column(db.String(50))
    district = db.Column(db.String(100))
    state = db.Column(db.String(100), default="Karnataka")
    user = db.relationship("User")


class ExpertProfile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), unique=True, nullable=False)
    qualification = db.Column(db.String(160))
    specialization = db.Column(db.String(160))
    experience_years = db.Column(db.Integer, default=0)
    bio = db.Column(db.Text)
    online_fee = db.Column(db.Float, default=0)
    field_fee = db.Column(db.Float, default=0)
    availability = db.Column(db.String(255))
    user = db.relationship("User")


class CustomerProfile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), unique=True, nullable=False)
    address = db.Column(db.Text)
    user = db.relationship("User")


class CropReport(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    farmer_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    crop = db.Column(db.String(100), nullable=False)
    image_path = db.Column(db.String(255))
    voice_text = db.Column(db.Text)
    description = db.Column(db.Text)
    ai_result = db.Column(db.Text)
    confidence = db.Column(db.Float)
    status = db.Column(db.String(50), default="AI reviewed")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    farmer = db.relationship("User")


class ExpertRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    farmer_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    expert_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    crop_report_id = db.Column(db.Integer, db.ForeignKey("crop_report.id"))
    consultation_type = db.Column(db.String(30), default="online")
    status = db.Column(db.String(40), default="Pending")
    farmer_message = db.Column(db.Text)
    expert_response = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    farmer = db.relationship("User", foreign_keys=[farmer_id])
    expert = db.relationship("User", foreign_keys=[expert_id])
    report = db.relationship("CropReport")


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    farmer_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    name = db.Column(db.String(160), nullable=False)
    crop = db.Column(db.String(100), nullable=False)
    quantity_kg = db.Column(db.Float, nullable=False)
    price_per_kg = db.Column(db.Float, nullable=False)
    location = db.Column(db.String(160), nullable=False)
    harvest_date = db.Column(db.String(40))
    quality = db.Column(db.String(80))
    description = db.Column(db.Text)
    active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    farmer = db.relationship("User")


class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    farmer_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False)
    quantity_kg = db.Column(db.Float, nullable=False)
    unit_price = db.Column(db.Float, nullable=False)
    total_amount = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(40), default="Payment Pending")
    payment_order_id = db.Column(db.String(120))
    payment_id = db.Column(db.String(120))
    delivery_address = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    customer = db.relationship("User", foreign_keys=[customer_id])
    farmer = db.relationship("User", foreign_keys=[farmer_id])
    product = db.relationship("Product")


class TransportRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False)
    pickup = db.Column(db.String(255), nullable=False)
    destination = db.Column(db.String(255), nullable=False)
    status = db.Column(db.String(40), default="Requested")
    provider = db.Column(db.String(80), default="Local transport")
    tracking_number = db.Column(db.String(120))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    order = db.relationship("Order")


def user():
    return db.session.get(User, session.get("user_id")) if session.get("user_id") else None


def required(role=None):
    def deco(fn):
        @wraps(fn)
        def w(*a, **k):
            u = user()
            if not u:
                return redirect(url_for("home"))
            if role and u.role != role:
                return redirect(url_for("dashboard"))
            return fn(*a, **k)
        return w
    return deco


@app.context_processor
def ctx():
    return {"current_user": user()}


@app.route("/")
def home():
    return render_template("home.html")


@app.route("/register/<role>", methods=["GET", "POST"])
def register(role):
    if role not in {"farmer", "expert", "customer"}:
        return redirect(url_for("home"))

    if request.method == "POST":
        email = request.form["email"].strip().lower()

        if User.query.filter_by(email=email).first():
            flash("Email already registered.")
            return redirect(request.url)

        u = User(
            role=role,
            name=request.form["name"],
            email=email,
            password_hash=generate_password_hash(request.form["password"]),
            phone=request.form.get("phone"),
            language=request.form.get("language", "en"),
            location=request.form.get("location")
        )

        db.session.add(u)
        db.session.flush()

        if role == "farmer":
            db.session.add(FarmerProfile(
                user_id=u.id,
                crop=request.form.get("crop"),
                farm_size=request.form.get("farm_size"),
                district=request.form.get("district"),
                state=request.form.get("state") or "Karnataka"
            ))

        elif role == "expert":
            db.session.add(ExpertProfile(
                user_id=u.id,
                qualification=request.form.get("qualification"),
                specialization=request.form.get("specialization"),
                experience_years=int(request.form.get("experience_years") or 0),
                bio=request.form.get("bio"),
                online_fee=float(request.form.get("online_fee") or 0),
                field_fee=float(request.form.get("field_fee") or 0),
                availability=request.form.get("availability")
            ))

        else:
            db.session.add(CustomerProfile(
                user_id=u.id,
                address=request.form.get("address")
            ))

        db.session.commit()
        return redirect(url_for("login", role=role))

    return render_template("register.html", role=role)


@app.route("/login/<role>", methods=["GET", "POST"])
def login(role):
    if request.method == "POST":
        u = User.query.filter_by(
            email=request.form["email"].strip().lower(),
            role=role
        ).first()

        if not u or not check_password_hash(u.password_hash, request.form["password"]):
            flash("Invalid login details.")
            return redirect(request.url)

        session.clear()
        session["user_id"] = u.id
        session["role"] = u.role
        return redirect(url_for("dashboard"))

    return render_template("login.html", role=role)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/dashboard")
@required()
def dashboard():
    u = user()

    if u.role == "farmer":
        p = FarmerProfile.query.filter_by(user_id=u.id).first()
        return render_template("farmer_dashboard.html", profile=p)

    if u.role == "expert":
        p = ExpertProfile.query.filter_by(user_id=u.id).first()
        reqs = ExpertRequest.query.order_by(ExpertRequest.created_at.desc()).all()
        return render_template("expert_dashboard.html", profile=p, requests=reqs)

    return render_template(
        "customer_dashboard.html",
        products=Product.query.filter_by(active=True).all(),
        orders=Order.query.filter_by(customer_id=u.id).all()
    )


@app.route("/profile", methods=["GET", "POST"])
@required()
def profile():
    u = user()

    if request.method == "POST":
        u.name = request.form["name"]
        u.phone = request.form.get("phone")
        u.location = request.form.get("location")
        u.language = request.form.get("language", "en")

        if u.role == "farmer":
            p = FarmerProfile.query.filter_by(user_id=u.id).first() or FarmerProfile(user_id=u.id)
            p.crop = request.form.get("crop")
            p.farm_size = request.form.get("farm_size")
            p.district = request.form.get("district")
            p.state = request.form.get("state")
            db.session.add(p)

        elif u.role == "expert":
            p = ExpertProfile.query.filter_by(user_id=u.id).first() or ExpertProfile(user_id=u.id)
            p.qualification = request.form.get("qualification")
            p.specialization = request.form.get("specialization")
            p.bio = request.form.get("bio")
            p.availability = request.form.get("availability")
            p.experience_years = int(request.form.get("experience_years") or 0)
            p.online_fee = float(request.form.get("online_fee") or 0)
            p.field_fee = float(request.form.get("field_fee") or 0)
            db.session.add(p)

        else:
            p = CustomerProfile.query.filter_by(user_id=u.id).first() or CustomerProfile(user_id=u.id)
            p.address = request.form.get("address")
            db.session.add(p)

        db.session.commit()
        flash("Profile saved.")
        return redirect(url_for("profile"))

    return render_template(
        "profile.html",
        farmer=FarmerProfile.query.filter_by(user_id=u.id).first(),
        expert=ExpertProfile.query.filter_by(user_id=u.id).first(),
        customer=CustomerProfile.query.filter_by(user_id=u.id).first()
    )


SUPPORTED_AUDIO_MIME_MAP = {
    "audio/wav": "audio/wav",
    "audio/x-wav": "audio/wav",
    "audio/wave": "audio/wav",
    "audio/webm": "audio/webm",
    "video/webm": "audio/webm",
    "audio/ogg": "audio/ogg",
    "audio/mp4": "audio/mp4",
    "audio/mpeg": "audio/mp3",
    "audio/mp3": "audio/mp3",
    "audio/aac": "audio/aac",
    "audio/flac": "audio/flac",
}


def _parse_gemini_json(raw_text):
    """Strip optional markdown code fences and parse JSON from a Gemini response."""
    import json

    cleaned = (raw_text or "").strip()
    if cleaned.startswith("```json"):
        cleaned = cleaned[7:]
    elif cleaned.startswith("```"):
        cleaned = cleaned[3:]
    if cleaned.endswith("```"):
        cleaned = cleaned[:-3]
    return json.loads(cleaned.strip())


@app.route("/api/transcribe", methods=["POST"])
def api_transcribe():
    """Transcribe recorded farmer voice audio using Gemini as a cross-browser fallback."""
    u = user()
    if not u:
        return jsonify(ok=False, error="Please log in to use voice transcription."), 401
    if u.role != "farmer":
        return jsonify(ok=False, error="Farmer account required."), 403

    key = os.getenv("GEMINI_API_KEY")
    if not key:
        return jsonify(ok=False, error="GEMINI_API_KEY is not configured in .env."), 503

    audio_file = request.files.get("audio")
    if not audio_file:
        return jsonify(ok=False, error="No audio recording received."), 400

    audio_bytes = audio_file.read()
    if not audio_bytes:
        return jsonify(ok=False, error="Recorded audio was empty."), 400
    if len(audio_bytes) > 7 * 1024 * 1024:
        return jsonify(ok=False, error="Recording is too large. Please keep it under 60 seconds."), 400

    raw_mime = (request.form.get("mime_type") or audio_file.mimetype or "audio/wav").split(";")[0].strip().lower()
    mime_type = SUPPORTED_AUDIO_MIME_MAP.get(raw_mime)
    if not mime_type:
        return jsonify(ok=False, error=f"Unsupported audio format: {raw_mime}"), 400

    lang = (request.form.get("language") or u.language or "en").strip().lower()
    lang_hint = (
        "Kannada (or Kannada/English mix if spoken that way)"
        if lang == "kn"
        else "English (or Indian English / local crop terms)"
    )

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=key)
        prompt = f"""Listen carefully to the farmer's audio describing a crop issue.
Expected language hint: {lang_hint}.

Transcribe ONLY the exact words spoken by the person in the language/script they used (for example English or Kannada).
If the audio contains only silence, background noise, or no clear speech, set speech_detected to false and transcript to "".
Do not invent, translate, summarize, or add commentary.

Return ONLY valid JSON:
{{"speech_detected": true, "transcript": ""}}"""

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=[prompt, types.Part.from_bytes(data=audio_bytes, mime_type=mime_type)],
            config=types.GenerateContentConfig(
                max_output_tokens=400,
                response_mime_type="application/json",
            ),
        )
        out = (response.text or "").strip()
        if not out:
            return jsonify(ok=False, error="Transcription service returned an empty response."), 502

        try:
            obj = _parse_gemini_json(out)
            speech_detected = bool(obj.get("speech_detected"))
            transcript = str(obj.get("transcript") or "").strip()
        except Exception:
            speech_detected = bool(out)
            transcript = out

        if not speech_detected or not transcript:
            return jsonify(ok=True, speech_detected=False, text="")

        return jsonify(ok=True, speech_detected=True, text=transcript)

    except Exception as e:
        print("GEMINI TRANSCRIBE ERROR:", repr(e), flush=True)
        return jsonify(ok=False, error=f"Voice transcription failed: {e}"), 502


@app.route("/crop-health", methods=["GET", "POST"])
@required("farmer")
def crop_health():

    if request.method == "GET":
        return render_template("crop_health.html")

    crop = request.form.get("crop", "")
    desc = request.form.get("description", "")
    voice = request.form.get("voice", "")
    language = request.form.get("language") or user().language or "en"

    file = request.files.get("image")
    filename = None

    if file and file.filename:
        filename = secure_filename(file.filename)
        filename = f"{user().id}_{datetime.now().strftime('%Y%m%d%H%M%S')}_{filename}"
        file.save(UPLOAD_DIR / filename)

    report = CropReport(
        farmer_id=user().id,
        crop=crop,
        image_path=filename,
        voice_text=voice,
        description=desc
    )

    db.session.add(report)
    db.session.commit()

    result, confidence = analyze_crop(
        filename,
        crop,
        desc,
        voice,
        language
    )

    report.ai_result = result
    report.confidence = confidence
    db.session.commit()

    return redirect(url_for("crop_result", rid=report.id))


def analyze_crop(path, crop, desc, voice, language="en"):
    """
    Analyze a farmer's crop image with Gemini.

    Returns:
        (result_json_string, confidence_float_or_none)
    """
    key = os.getenv("GEMINI_API_KEY")
    print("GEMINI KEY PRESENT:", bool(key), flush=True)

    if not key:
        return "Add GEMINI_API_KEY to .env to enable live AI analysis.", None

    try:
        from google import genai
        from google.genai import types
        import json
        import time

        client = genai.Client(api_key=key)

        prompt = f"""
You are an agricultural decision-support assistant.

The farmer may submit ANY crop.

Selected crop: {crop or "Not specified"}
Farmer description: {desc or "Not provided"}
Voice transcription: {voice or "Not provided"}

Analyze the uploaded crop image if an image was provided.

Output language instructions:
- If language is "kn", write all farmer-facing text values in Kannada.
- If language is "en", write all farmer-facing text values in English.
- Keep JSON field names in English.
- Keep recommended_expert in English for expert matching.
- Use simple language that farmers can understand.

Tasks:
1. Identify the crop visible in the image.
2. Identify a POSSIBLE disease, pest, nutrient deficiency, environmental problem,
   or other visible issue.
3. Describe only symptoms that are reasonably visible.
4. Give safe, general agricultural advice.
5. If the image is unclear, the crop cannot be identified reliably, or the
   evidence is insufficient, set escalation_needed to true.
6. Never claim a confirmed diagnosis.
7. Never provide dangerous pesticide dosage instructions.
8. Recommend consultation with an agricultural expert when uncertain.
9. Select the most suitable expert category from the approved categories below.
10. Give a short reason for the expert recommendation.

Approved expert categories:
- Plant Pathologist
- Entomologist
- Soil Scientist
- Agronomist
- Agricultural Engineer
- General Agricultural Expert

Return ONLY valid JSON using exactly these fields:
{{
  "crop_identified": "crop visible in image, or Unknown",
  "possible_issue": "possible issue, or Unable to determine",
  "confidence_percent": 0,
  "observed_symptoms": "visible symptoms, or Unable to determine",
  "advisory": "safe general advisory",
  "escalation_needed": true,
  "recommended_expert": "One approved expert category in English",
  "expert_reason": "Reason for recommending this expert in the selected language"
}}

confidence_percent must be a number from 0 to 100.
"""

        contents = [prompt]

        if path:
            image_path = UPLOAD_DIR / path

            if image_path.exists() and image_path.is_file():
                image_bytes = image_path.read_bytes()
                mime_type = mimetypes.guess_type(str(image_path))[0] or "image/jpeg"

                if not mime_type.startswith("image/"):
                    return "The uploaded file is not a supported image.", None

                contents.append(
                    types.Part.from_bytes(
                        data=image_bytes,
                        mime_type=mime_type
                    )
                )
            else:
                print("GEMINI IMAGE NOT FOUND:", str(image_path), flush=True)

        # One request only: faster response and no hidden retry delays.
        try:
            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=contents,
                config=types.GenerateContentConfig(
                    max_output_tokens=700,
                    response_mime_type="application/json",
                ),
            )
        except Exception as e:
            print("GEMINI ERROR:", repr(e), flush=True)
            return f"AI service error: {e}", None

        out = (response.text or "").strip()

        if not out:
            return "AI service returned an empty response.", None

        # Parse Gemini's JSON response safely.
        try:
            obj = _parse_gemini_json(out)

            # Normalize confidence.
            raw_conf = obj.get("confidence_percent")

            try:
                conf = float(raw_conf)
            except (TypeError, ValueError):
                conf = None

            if conf is not None:
                conf = max(0.0, min(100.0, conf))
                obj["confidence_percent"] = conf

            # Ensure the expected fields always exist for the result page.
            obj.setdefault("crop_identified", "Unknown")
            obj.setdefault("possible_issue", "Unable to determine")
            obj.setdefault("observed_symptoms", "Unable to determine")
            obj.setdefault("advisory", "Please consult an agricultural expert if symptoms persist.")
            obj.setdefault("escalation_needed", conf is None or conf < 60)
            obj.setdefault("recommended_expert", "General Agricultural Expert")
            obj.setdefault("expert_reason", "An agricultural expert can review this crop issue.")

            out = json.dumps(obj, ensure_ascii=False, indent=2)

        except Exception as e:
            print("GEMINI JSON PARSE ERROR:", repr(e), flush=True)
            conf = None

            # Keep the raw AI answer visible instead of crashing the request.
            out = json.dumps(
                {
                    "crop_identified": crop or "Unknown",
                    "possible_issue": "AI returned an unstructured response",
                    "confidence_percent": None,
                    "observed_symptoms": "",
                    "advisory": out,
                    "escalation_needed": True,
                    "recommended_expert": "General Agricultural Expert",
                    "expert_reason": "An agricultural expert can review this crop issue."
                },
                ensure_ascii=False,
                indent=2,
            )

        return out, conf

    except Exception as e:
        print("GEMINI OUTER ERROR:", repr(e), flush=True)
        return f"AI service error: {e}", None


@app.route("/crop-result/<int:rid>")
@required("farmer")
def crop_result(rid):
    r = CropReport.query.get_or_404(rid)

    if r.farmer_id != user().id:
        return redirect(url_for("dashboard"))

    return render_template("crop_result.html", report=r)


@app.route("/uploads/<filename>")
def uploaded_file(filename):
    return send_from_directory(UPLOAD_DIR, filename)


@app.route("/experts")
@required("farmer")
def experts():
    return render_template("experts.html", experts=ExpertProfile.query.all())


@app.route("/expert/request/<int:eid>", methods=["POST"])
@required("farmer")
def expert_request(eid):
    r = ExpertRequest(
        farmer_id=user().id,
        expert_id=eid,
        consultation_type=request.form.get("consultation_type", "online"),
        farmer_message=request.form.get("message")
    )

    db.session.add(r)
    db.session.commit()
    flash("Consultation request sent.")
    return redirect(url_for("experts"))


@app.route("/expert/case/<int:rid>", methods=["GET", "POST"])
@required("expert")
def expert_case(rid):
    r = ExpertRequest.query.get_or_404(rid)

    if request.method == "POST":
        a = request.form.get("action")
        r.expert_id = user().id
        r.status = {
            "accept": "Accepted",
            "reject": "Rejected",
            "respond": "Expert Responded"
        }.get(a, r.status)

        if a == "respond":
            r.expert_response = request.form.get("expert_response")

        db.session.commit()
        return redirect(url_for("expert_case", rid=rid))

    return render_template("expert_case.html", req=r)


@app.route("/products")
@required()
def products():
    return render_template("products.html", products=Product.query.filter_by(active=True).all())


@app.route("/products/new", methods=["GET", "POST"])
@required("farmer")
def new_product():
    if request.method == "POST":
        p = Product(
            farmer_id=user().id,
            name=request.form["name"],
            crop=request.form["crop"],
            quantity_kg=float(request.form["quantity_kg"]),
            price_per_kg=float(request.form["price_per_kg"]),
            location=request.form["location"],
            harvest_date=request.form.get("harvest_date"),
            quality=request.form.get("quality"),
            description=request.form.get("description")
        )

        db.session.add(p)
        db.session.commit()
        return redirect(url_for("products"))

    return render_template("new_product.html")


@app.route("/products/<int:pid>")
@required()
def product_detail(pid):
    return render_template("product_detail.html", product=Product.query.get_or_404(pid))


@app.route("/orders/create/<int:pid>", methods=["POST"])
@required("customer")
def create_order(pid):
    p = Product.query.get_or_404(pid)
    qty = float(request.form["quantity_kg"])

    if qty <= 0 or qty > p.quantity_kg:
        flash("Invalid quantity.")
        return redirect(url_for("product_detail", pid=pid))

    o = Order(
        customer_id=user().id,
        farmer_id=p.farmer_id,
        product_id=p.id,
        quantity_kg=qty,
        unit_price=p.price_per_kg,
        total_amount=qty * p.price_per_kg,
        delivery_address=request.form["delivery_address"]
    )

    db.session.add(o)
    db.session.commit()

    if os.getenv("RAZORPAY_KEY_ID") and os.getenv("RAZORPAY_KEY_SECRET"):

        import razorpay

        c = razorpay.Client(
            auth=(
                os.getenv("RAZORPAY_KEY_ID"),
                os.getenv("RAZORPAY_KEY_SECRET")
            )
        )

        ro = c.order.create({
            "amount": int(o.total_amount * 100),
            "currency": "INR",
            "receipt": f"KB-{o.id}"
        })

        o.payment_order_id = ro["id"]
        db.session.commit()

        return render_template(
            "payment.html",
            order=o,
            key_id=os.getenv("RAZORPAY_KEY_ID")
        )

    # Demo payment mode
    o.payment_id = f"DEMO-{o.id}"
    o.status = "Paid"
    db.session.commit()

    flash("Demo payment successful! Your order has been placed.")
    return redirect(url_for("orders"))


@app.route("/payment/verify", methods=["POST"])
@required("customer")
def payment_verify():
    d = request.get_json()
    o = Order.query.get_or_404(int(d["order_id"]))

    msg = f'{d["razorpay_order_id"]}|{d["razorpay_payment_id"]}'.encode()

    expected = hmac.new(
        os.getenv("RAZORPAY_KEY_SECRET", "").encode(),
        msg,
        hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(expected, d["razorpay_signature"]):
        return jsonify(ok=False, error="Signature verification failed"), 400

    o.payment_id = d["razorpay_payment_id"]
    o.status = "Paid"
    db.session.commit()

    return jsonify(ok=True, redirect=url_for("orders"))


@app.route("/orders")
@required("customer")
def orders():
    return render_template(
        "orders.html",
        orders=Order.query.filter_by(customer_id=user().id).order_by(Order.created_at.desc()).all()
    )


@app.route("/farmer-orders")
@required("farmer")
def farmer_orders():
    return render_template(
        "farmer_orders.html",
        orders=Order.query.filter_by(farmer_id=user().id).order_by(Order.created_at.desc()).all()
    )


@app.route("/transport/<int:oid>", methods=["GET", "POST"])
@required("farmer")
def transport(oid):
    o = Order.query.get_or_404(oid)

    if o.farmer_id != user().id:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        db.session.add(TransportRequest(
            order_id=oid,
            pickup=request.form["pickup"],
            destination=request.form["destination"]
        ))

        db.session.commit()
        flash("Transport request recorded.")
        return redirect(url_for("farmer_orders"))

    return render_template("transport.html", order=o)


@app.route("/weather")
@required()
def weather():
    return render_template("weather.html")


@app.route("/api/weather")
@required()
def api_weather():

    # 1. Get the location entered by the user.
    # If no location is entered, use the profile location.
    loc = request.args.get("location") or user().location

    language = request.args.get("lang", "en").lower()

    if language not in ["en", "kn"]:
        language = "en"

    if not loc or not loc.strip():
        return jsonify(
            error=(
                "Please enter a location."
                if language == "en"
                else "ದಯವಿಟ್ಟು ಸ್ಥಳದ ಹೆಸರನ್ನು ನಮೂದಿಸಿ."
            )
        ), 400

    loc = loc.strip()

    try:

        # 2. Find the location anywhere in the world.
        geocoding_response = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={
                "name": loc,
                "count": 5,
                "language": "en",
                "format": "json"
            },
            timeout=15
        )

        geocoding_response.raise_for_status()
        geocoding_data = geocoding_response.json()

        if not geocoding_data.get("results"):
            return jsonify(
                error=(
                    "Location not found. Try another place name."
                    if language == "en"
                    else "ಸ್ಥಳ ಕಂಡುಬಂದಿಲ್ಲ. ಬೇರೆ ಸ್ಥಳದ ಹೆಸರನ್ನು ಪ್ರಯತ್ನಿಸಿ."
                )
            ), 404

        # Use the first matching location.
        location_data = geocoding_data["results"][0]

        latitude = location_data["latitude"]
        longitude = location_data["longitude"]

        # 3. Request current weather, hourly forecast and 7-day forecast.
        weather_response = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": latitude,
                "longitude": longitude,

                "current": (
                    "temperature_2m,"
                    "relative_humidity_2m,"
                    "apparent_temperature,"
                    "is_day,"
                    "precipitation,"
                    "rain,"
                    "showers,"
                    "snowfall,"
                    "weather_code,"
                    "wind_speed_10m,"
                    "wind_direction_10m"
                ),

                "hourly": (
                    "temperature_2m,"
                    "relative_humidity_2m,"
                    "precipitation_probability,"
                    "precipitation,"
                    "weather_code,"
                    "wind_speed_10m,"
                    "wind_direction_10m"
                ),

                "daily": (
                    "weather_code,"
                    "temperature_2m_max,"
                    "temperature_2m_min,"
                    "precipitation_probability_max,"
                    "sunrise,"
                    "sunset"
                ),

                "forecast_days": 7,
                "timezone": "auto"
            },
            timeout=20
        )

        weather_response.raise_for_status()
        weather_data = weather_response.json()

        current = weather_data.get("current", {})
        hourly = weather_data.get("hourly", {})

        # 4. Keep the next 24 hours of hourly forecast.
        hourly_times = hourly.get("time", [])
        current_time = current.get("time", "")

        start_index = 0

        if current_time:
            for i, forecast_time in enumerate(hourly_times):
                if forecast_time >= current_time:
                    start_index = i
                    break

        end_index = start_index + 24

        # Trim hourly arrays to the next 24 hours.
        for key, values in hourly.items():
            if isinstance(values, list):
                hourly[key] = values[start_index:end_index]

        # 5. Generate farming alerts for the next 2 hours.
        alerts = []

        rain_probability = hourly.get(
            "precipitation_probability", []
        )

        rainfall = hourly.get("precipitation", [])

        wind_speed = hourly.get("wind_speed_10m", [])

        temperatures = hourly.get("temperature_2m", [])

        weather_codes = hourly.get("weather_code", [])

        for i in range(min(2, len(rain_probability))):

            probability = rain_probability[i] or 0

            rain_amount = (
                rainfall[i] or 0
                if i < len(rainfall)
                else 0
            )

            wind = (
                wind_speed[i] or 0
                if i < len(wind_speed)
                else 0
            )

            temperature = (
                temperatures[i] or 0
                if i < len(temperatures)
                else 0
            )

            weather_code = (
                weather_codes[i]
                if i < len(weather_codes)
                else 0
            )

            # Rain warning
            if probability >= 60 or rain_amount >= 0.5:

                if language == "kn":
                    message = (
                        "ಮುಂದಿನ 2 ಗಂಟೆಗಳಲ್ಲಿ ಮಳೆಯ ಸಾಧ್ಯತೆ ಇದೆ. "
                        "ಕೀಟನಾಶಕ ಸಿಂಪಡಿಸುವುದನ್ನು ಮುಂದೂಡಿ."
                    )
                else:
                    message = (
                        "Rain is possible in the next 2 hours. "
                        "Avoid spraying pesticides."
                    )

                alerts.append({
                    "type": "rain",
                    "message": message
                })

                break

        # Strong wind warning
        if any((v or 0) >= 25 for v in wind_speed[:2]):

            if language == "kn":
                message = (
                    "ಬಲವಾದ ಗಾಳಿ ಬೀಸುವ ಸಾಧ್ಯತೆ ಇದೆ. "
                    "ಸಿಂಪಡಣೆ ಮಾಡುವಾಗ ಎಚ್ಚರಿಕೆ ವಹಿಸಿ."
                )
            else:
                message = (
                    "Strong winds may occur. Be careful "
                    "when spraying pesticides."
                )

            alerts.append({
                "type": "wind",
                "message": message
            })

        # High temperature warning
        if any((v or 0) >= 38 for v in temperatures[:2]):

            if language == "kn":
                message = (
                    "ಹೆಚ್ಚಿನ ತಾಪಮಾನ ದಾಖಲಾಗುವ ಸಾಧ್ಯತೆ ಇದೆ. "
                    "ಬೆಳೆಗಳಿಗೆ ನೀರಿನ ವ್ಯವಸ್ಥೆ ಮಾಡಿ."
                )
            else:
                message = (
                    "High temperatures are expected. "
                    "Check the water needs of your crops."
                )

            alerts.append({
                "type": "heat",
                "message": message
            })

        # 6. Return all weather information to the frontend.
        return jsonify(
            location=location_data,
            weather=weather_data,
            alerts=alerts,
            language=language
        )

    except requests.exceptions.Timeout:

        return jsonify(
            error=(
                "Weather service timed out. Please try again."
                if language == "en"
                else "ಹವಾಮಾನ ಸೇವೆಯ ಸಮಯ ಮುಗಿದಿದೆ. ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ."
            )
        ), 503

    except requests.exceptions.RequestException:

        return jsonify(
            error=(
                "Unable to connect to the weather service."
                if language == "en"
                else "ಹವಾಮಾನ ಸೇವೆಯನ್ನು ಸಂಪರ್ಕಿಸಲು ಸಾಧ್ಯವಾಗುತ್ತಿಲ್ಲ."
            )
        ), 503

    except (ValueError, KeyError, TypeError):

        return jsonify(
            error=(
                "Unable to process weather information."
                if language == "en"
                else "ಹವಾಮಾನ ಮಾಹಿತಿಯನ್ನು ಪ್ರಕ್ರಿಯೆಗೊಳಿಸಲು ಸಾಧ್ಯವಾಗುತ್ತಿಲ್ಲ."
            )
        ), 500


@app.route("/market")
@required()
def market():
    return render_template("market.html")

print("MARKET ROUTE REGISTERED")


@app.route("/api/market", methods=["GET", "POST"])
@required()
def api_market():

    url = os.getenv("MARKET_API_URL")
    token = os.getenv("MARKET_API_KEY")

    if not url or not token:
        return jsonify(
            verified=False,
            message="Market API configuration is missing."
        ), 503

    if request.method == "GET":
        return jsonify(
            verified=False,
            message="Select a crop and district to view market prices."
        )

    data = request.get_json(silent=True) or {}

    try:
        commodity_id = int(data["commodity_id"])
        state_id = int(data.get("state_id", 8))

        district_ids = data.get("district_id", [104])
        if not isinstance(district_ids, list):
            district_ids = [district_ids]

        district_ids = [int(x) for x in district_ids]

        market_ids = data.get("market_id", [])
        if not isinstance(market_ids, list):
            market_ids = [market_ids]

        market_ids = [int(x) for x in market_ids]

        from_date = data["from_date"]
        to_date = data["to_date"]

    except (KeyError, TypeError, ValueError):
        return jsonify(
            verified=False,
            message="Please provide valid crop and date details."
        ), 400

    payload = {
        "commodity_id": commodity_id,
        "state_id": state_id,
        "district_id": district_ids,
        "market_id": market_ids,
        "from_date": from_date,
        "to_date": to_date
    }

    print("CEDA REQUEST:", payload)

    try:
        response = requests.post(
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            },
            json=payload,
            timeout=60
        )

        print("CEDA STATUS:", response.status_code)

        response.raise_for_status()

        result = response.json()

        print("CEDA RESPONSE RECEIVED")

        return jsonify(
            verified=True,
            data=result
        )

    except requests.Timeout:
        print("CEDA ERROR: Request timed out")

        return jsonify(
            verified=False,
            message="Market server is taking too long. Please try again."
        ), 504

    except requests.HTTPError as e:
        print("CEDA HTTP ERROR:", repr(e))
        print("CEDA RESPONSE:", response.text[:1000])

        return jsonify(
            verified=False,
            message=f"CEDA server returned HTTP {response.status_code}."
        ), 502

    except requests.RequestException as e:
        print("CEDA CONNECTION ERROR:", repr(e))

        return jsonify(
            verified=False,
            message="Unable to connect to the CEDA market server."
        ), 502

    except ValueError as e:
        print("CEDA JSON ERROR:", repr(e))

        return jsonify(
            verified=False,
            message="CEDA returned an invalid response."
        ), 502

# --------------------------------------------------
# GOVERNMENT SCHEMES FOR FARMERS
# --------------------------------------------------

GOVERNMENT_SCHEMES = [
    {
        "id": "pmkisan",
        "name": "PM-KISAN Samman Nidhi",
        "category": "Income Support",
        "description": "Financial support for eligible landholding farmer families.",
        "benefits": "Eligible families receive Rs. 6,000 per year in three installments.",
        "eligibility": [
            "Eligible landholding farmer family",
            "Subject to the scheme's exclusion criteria",
            "Land and beneficiary details must be verified"
        ],
        "documents": [
            "Aadhaar card",
            "Bank passbook or account details",
            "Land ownership or land record details",
            "Registered mobile number"
        ],
        "steps": [
            "Open the official PM-KISAN website.",
            "Choose New Farmer Registration.",
            "Enter the required personal and land details.",
            "Complete Aadhaar authentication.",
            "Submit the application and check its status."
        ],
        "official_url": "https://pmkisan.gov.in/",
        "label": "Central Government"
    },
    {
        "id": "pmfby",
        "name": "Pradhan Mantri Fasal Bima Yojana",
        "category": "Crop Insurance",
        "description": "Crop insurance support against specified crop losses and risks.",
        "benefits": "Insurance protection for eligible notified crops and areas.",
        "eligibility": [
            "Farmers growing notified crops in notified areas",
            "Must satisfy current seasonal enrollment conditions",
            "Tenant farmers may need valid cultivation documents"
        ],
        "documents": [
            "Aadhaar card or accepted identity document",
            "Bank account details",
            "Land ownership or cultivation records",
            "Sowing certificate or crop declaration, where required",
            "Mobile number",
            "Lease or tenancy documents, if applicable"
        ],
        "steps": [
            "Visit the official PMFBY website.",
            "Check the notified crops and enrollment dates.",
            "Choose the applicable farmer registration or enrollment option.",
            "Provide crop, land and bank information.",
            "Upload the documents requested by the application portal.",
            "Save the application number and track its status."
        ],
        "official_url": "https://pmfby.gov.in/",
        "label": "Central Government"
    },
    {
        "id": "fruits",
        "name": "FRUITS Farmer Registration - Karnataka",
        "category": "Farmer Registration",
        "description": "Karnataka's Farmer Registration and Unified Beneficiary Information System.",
        "benefits": "Provides a unified farmer identification and registration facility to support access to eligible departmental schemes.",
        "eligibility": [
            "Farmers undertaking agriculture or allied activities in Karnataka",
            "Registration details are subject to government verification"
        ],
        "documents": [
            "Aadhaar card",
            "Land records or RTC, where applicable",
            "Bank account details",
            "Mobile number",
            "Other identity or activity documents requested by the department"
        ],
        "steps": [
            "Open the Karnataka FRUITS portal.",
            "Check the farmer registration option.",
            "Enter the requested personal and agricultural details.",
            "Provide land and bank details where required.",
            "Complete verification and save your farmer registration ID."
        ],
        "official_url": "https://fruits.karnataka.gov.in/",
        "label": "Karnataka Government"
    },
    {
        "id": "raitamitra",
        "name": "Karnataka Raita Mitra",
        "category": "Agriculture Services",
        "description": "Karnataka Agriculture Department's official information and farmer-service portal.",
        "benefits": "Access agriculture department information, services, schemes and related resources.",
        "eligibility": [
            "Applicable conditions depend on the individual scheme or service"
        ],
        "documents": [
            "Aadhaar card",
            "Farmer registration details",
            "Land records, where applicable",
            "Bank details, where applicable",
            "Additional documents specified by the relevant scheme"
        ],
        "steps": [
            "Visit the official Raita Mitra website.",
            "Find the relevant agriculture scheme or service.",
            "Read its eligibility and application instructions.",
            "Follow the official application process."
        ],
        "official_url": "https://raitamitra.karnataka.gov.in/",
        "label": "Karnataka Government"
    }
]
GOVERNMENT_SCHEMES_KN = {
    "pmkisan": {
        "name": "ಪಿಎಂ ಕಿಸಾನ್ ಸಮ್ಮಾನ್ ನಿಧಿ",
        "category": "ಆರ್ಥಿಕ ನೆರವು",
        "description": "ಅರ್ಹ ಭೂಮಿ ಹೊಂದಿರುವ ರೈತ ಕುಟುಂಬಗಳಿಗೆ ಆರ್ಥಿಕ ನೆರವು.",
        "benefits": "ಅರ್ಹ ರೈತ ಕುಟುಂಬಗಳಿಗೆ ವರ್ಷಕ್ಕೆ ₹6,000 ಮೂರು ಕಂತುಗಳಲ್ಲಿ ದೊರೆಯುತ್ತದೆ.",
        "eligibility": [
            "ಅರ್ಹ ಭೂಮಿ ಹೊಂದಿರುವ ರೈತ ಕುಟುಂಬವಾಗಿರಬೇಕು",
            "ಯೋಜನೆಯ ಅನರ್ಹತಾ ನಿಯಮಗಳಿಗೆ ಒಳಪಟ್ಟಿರುತ್ತದೆ",
            "ಭೂಮಿ ಮತ್ತು ಫಲಾನುಭವಿಗಳ ವಿವರಗಳನ್ನು ಪರಿಶೀಲಿಸಲಾಗುತ್ತದೆ"
        ],
        "documents": [
            "ಆಧಾರ್ ಕಾರ್ಡ್",
            "ಬ್ಯಾಂಕ್ ಪಾಸ್‌ಬುಕ್ ಅಥವಾ ಖಾತೆ ವಿವರಗಳು",
            "ಭೂಮಿ ಮಾಲೀಕತ್ವದ ದಾಖಲೆಗಳು",
            "ನೋಂದಾಯಿತ ಮೊಬೈಲ್ ಸಂಖ್ಯೆ"
        ],
        "steps": [
            "ಅಧಿಕೃತ ಪಿಎಂ ಕಿಸಾನ್ ವೆಬ್‌ಸೈಟ್ ತೆರೆಯಿರಿ.",
            "ಹೊಸ ರೈತ ನೋಂದಣಿ ಆಯ್ಕೆಮಾಡಿ.",
            "ವೈಯಕ್ತಿಕ ಮತ್ತು ಭೂಮಿಯ ವಿವರಗಳನ್ನು ನಮೂದಿಸಿ.",
            "ಆಧಾರ್ ದೃಢೀಕರಣ ಪೂರ್ಣಗೊಳಿಸಿ.",
            "ಅರ್ಜಿ ಸಲ್ಲಿಸಿ ಮತ್ತು ಸ್ಥಿತಿಯನ್ನು ಪರಿಶೀಲಿಸಿ."
        ]
    },

    "pmfby": {
        "name": "ಪ್ರಧಾನ ಮಂತ್ರಿ ಫಸಲ್ ಬಿಮಾ ಯೋಜನೆ",
        "category": "ಬೆಳೆ ವಿಮೆ",
        "description": "ನಿರ್ದಿಷ್ಟ ಬೆಳೆ ನಷ್ಟ ಮತ್ತು ಅಪಾಯಗಳ ವಿರುದ್ಧ ಬೆಳೆ ವಿಮೆ ರಕ್ಷಣೆ.",
        "benefits": "ಅಧಿಸೂಚಿತ ಬೆಳೆಗಳು ಮತ್ತು ಪ್ರದೇಶಗಳಿಗೆ ವಿಮಾ ರಕ್ಷಣೆ.",
        "eligibility": [
            "ಅಧಿಸೂಚಿತ ಪ್ರದೇಶಗಳಲ್ಲಿ ಅಧಿಸೂಚಿತ ಬೆಳೆ ಬೆಳೆಯುವ ರೈತರು",
            "ಆ ಋತುವಿನ ನೋಂದಣಿ ನಿಯಮಗಳನ್ನು ಪೂರೈಸಬೇಕು",
            "ಗುತ್ತಿಗೆ ರೈತರಿಗೆ ಮಾನ್ಯ ಕೃಷಿ ದಾಖಲೆಗಳು ಬೇಕಾಗಬಹುದು"
        ],
        "documents": [
            "ಆಧಾರ್ ಕಾರ್ಡ್ ಅಥವಾ ಮಾನ್ಯ ಗುರುತಿನ ದಾಖಲೆ",
            "ಬ್ಯಾಂಕ್ ಖಾತೆ ವಿವರಗಳು",
            "ಭೂಮಿ ಅಥವಾ ಕೃಷಿ ದಾಖಲೆಗಳು",
            "ಬಿತ್ತನೆ ಪ್ರಮಾಣಪತ್ರ ಅಥವಾ ಬೆಳೆ ಘೋಷಣೆ, ಅಗತ್ಯವಿದ್ದರೆ",
            "ಮೊಬೈಲ್ ಸಂಖ್ಯೆ",
            "ಗುತ್ತಿಗೆ ಅಥವಾ ಬಾಡಿಗೆ ಕೃಷಿ ದಾಖಲೆಗಳು, ಅನ್ವಯಿಸಿದರೆ"
        ],
        "steps": [
            "ಅಧಿಕೃತ ಪಿಎಂಎಫ್‌ಬಿವೈ ವೆಬ್‌ಸೈಟ್ ತೆರೆಯಿರಿ.",
            "ಅಧಿಸೂಚಿತ ಬೆಳೆಗಳು ಮತ್ತು ನೋಂದಣಿ ದಿನಾಂಕಗಳನ್ನು ಪರಿಶೀಲಿಸಿ.",
            "ಅನ್ವಯಿಸುವ ರೈತ ನೋಂದಣಿ ಆಯ್ಕೆಯನ್ನು ಆರಿಸಿ.",
            "ಬೆಳೆ, ಭೂಮಿ ಮತ್ತು ಬ್ಯಾಂಕ್ ವಿವರಗಳನ್ನು ನಮೂದಿಸಿ.",
            "ಅಗತ್ಯವಿರುವ ದಾಖಲೆಗಳನ್ನು ಅಪ್‌ಲೋಡ್ ಮಾಡಿ.",
            "ಅರ್ಜಿ ಸಂಖ್ಯೆಯನ್ನು ಉಳಿಸಿ ಮತ್ತು ಸ್ಥಿತಿಯನ್ನು ಪರಿಶೀಲಿಸಿ."
        ]
    },

    "fruits": {
        "name": "ಕರ್ನಾಟಕ FRUITS ರೈತ ನೋಂದಣಿ",
        "category": "ರೈತ ನೋಂದಣಿ",
        "description": "ಕರ್ನಾಟಕದ ರೈತರ ನೋಂದಣಿ ಮತ್ತು ಏಕೀಕೃತ ಫಲಾನುಭವಿ ಮಾಹಿತಿ ವ್ಯವಸ್ಥೆ.",
        "benefits": "ವಿವಿಧ ಸರ್ಕಾರಿ ಇಲಾಖೆಗಳ ಯೋಜನೆಗಳಿಗೆ ಅರ್ಹ ರೈತರಿಗೆ ಏಕೀಕೃತ ಗುರುತಿನ ಮತ್ತು ನೋಂದಣಿ ಸೌಲಭ್ಯ.",
        "eligibility": [
            "ಕರ್ನಾಟಕದಲ್ಲಿ ಕೃಷಿ ಅಥವಾ ಸಂಬಂಧಿತ ಚಟುವಟಿಕೆಗಳಲ್ಲಿ ತೊಡಗಿರುವ ರೈತರು",
            "ನೋಂದಣಿ ವಿವರಗಳು ಸರ್ಕಾರಿ ಪರಿಶೀಲನೆಗೆ ಒಳಪಟ್ಟಿರುತ್ತವೆ"
        ],
        "documents": [
            "ಆಧಾರ್ ಕಾರ್ಡ್",
            "ಭೂ ದಾಖಲೆಗಳು ಅಥವಾ RTC, ಅಗತ್ಯವಿದ್ದರೆ",
            "ಬ್ಯಾಂಕ್ ಖಾತೆ ವಿವರಗಳು",
            "ಮೊಬೈಲ್ ಸಂಖ್ಯೆ",
            "ಇಲಾಖೆ ಕೇಳುವ ಇತರ ದಾಖಲೆಗಳು"
        ],
        "steps": [
            "ಕರ್ನಾಟಕ FRUITS ಪೋರ್ಟಲ್ ತೆರೆಯಿರಿ.",
            "ರೈತ ನೋಂದಣಿ ಆಯ್ಕೆಯನ್ನು ಪರಿಶೀಲಿಸಿ.",
            "ವೈಯಕ್ತಿಕ ಮತ್ತು ಕೃಷಿ ವಿವರಗಳನ್ನು ನಮೂದಿಸಿ.",
            "ಅಗತ್ಯವಿದ್ದರೆ ಭೂಮಿ ಮತ್ತು ಬ್ಯಾಂಕ್ ವಿವರಗಳನ್ನು ನೀಡಿ.",
            "ಪರಿಶೀಲನೆ ಪೂರ್ಣಗೊಳಿಸಿ ರೈತ ನೋಂದಣಿ ಸಂಖ್ಯೆಯನ್ನು ಉಳಿಸಿಕೊಳ್ಳಿ."
        ]
    },

    "raitamitra": {
        "name": "ಕರ್ನಾಟಕ ರೈತ ಮಿತ್ರ",
        "category": "ಕೃಷಿ ಸೇವೆಗಳು",
        "description": "ಕರ್ನಾಟಕ ಕೃಷಿ ಇಲಾಖೆಯ ಅಧಿಕೃತ ಮಾಹಿತಿ ಮತ್ತು ರೈತ ಸೇವೆಗಳ ಪೋರ್ಟಲ್.",
        "benefits": "ಕೃಷಿ ಇಲಾಖೆ ಮಾಹಿತಿ, ಸೇವೆಗಳು, ಯೋಜನೆಗಳು ಮತ್ತು ಸಂಬಂಧಿತ ಸಂಪನ್ಮೂಲಗಳನ್ನು ಪಡೆಯಬಹುದು.",
        "eligibility": [
            "ಅರ್ಹತಾ ನಿಯಮಗಳು ಆಯಾ ಯೋಜನೆ ಅಥವಾ ಸೇವೆಯನ್ನು ಅವಲಂಬಿಸಿರುತ್ತವೆ"
        ],
        "documents": [
            "ಆಧಾರ್ ಕಾರ್ಡ್",
            "ರೈತ ನೋಂದಣಿ ವಿವರಗಳು",
            "ಭೂ ದಾಖಲೆಗಳು, ಅಗತ್ಯವಿದ್ದರೆ",
            "ಬ್ಯಾಂಕ್ ವಿವರಗಳು, ಅಗತ್ಯವಿದ್ದರೆ",
            "ಸಂಬಂಧಿತ ಯೋಜನೆ ಕೇಳುವ ಹೆಚ್ಚುವರಿ ದಾಖಲೆಗಳು"
        ],
        "steps": [
            "ಅಧಿಕೃತ ರೈತ ಮಿತ್ರ ವೆಬ್‌ಸೈಟ್ ತೆರೆಯಿರಿ.",
            "ಸಂಬಂಧಿತ ಕೃಷಿ ಯೋಜನೆ ಅಥವಾ ಸೇವೆಯನ್ನು ಹುಡುಕಿ.",
            "ಅರ್ಹತೆ ಮತ್ತು ಅರ್ಜಿ ಸೂಚನೆಗಳನ್ನು ಓದಿ.",
            "ಅಧಿಕೃತ ಅರ್ಜಿ ಪ್ರಕ್ರಿಯೆಯನ್ನು ಅನುಸರಿಸಿ."
        ]
    }
}
@app.route("/schemes")
@required("farmer")
def schemes():

    search = request.args.get("search", "").strip().lower()
    language = request.args.get("lang", "en")

    if language not in ["en", "kn"]:
        language = "en"

    if language == "kn":
        selected_schemes = []

        for scheme in GOVERNMENT_SCHEMES:
            kannada = GOVERNMENT_SCHEMES_KN.get(scheme["id"])

            if kannada:
                translated = scheme.copy()
                translated.update(kannada)

                if (
                    not search
                    or search in translated["name"].lower()
                    or search in translated["category"].lower()
                    or search in translated["description"].lower()
                ):
                    selected_schemes.append(translated)

    else:
        selected_schemes = [
            scheme for scheme in GOVERNMENT_SCHEMES
            if (
                not search
                or search in scheme["name"].lower()
                or search in scheme["category"].lower()
                or search in scheme["description"].lower()
            )
        ]

    return render_template(
        "schemes.html",
        schemes=selected_schemes,
        search=search,
        language=language
    )

with app.app_context():
    db.create_all()




@app.route("/api/commodities")
@required()
def api_commodities():

    import json
    import os

    cache_file = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "commodities_cache.json"
    )

    # 1. Try cached crop list first
    try:
        if os.path.exists(cache_file):
            with open(cache_file, "r", encoding="utf-8") as f:
                cached_data = json.load(f)

            if cached_data:
                return jsonify(
                    success=True,
                    data=cached_data,
                    cached=True
                )

    except (OSError, ValueError) as e:
        print("COMMODITY CACHE ERROR:", repr(e))

    # 2. Fetch from CEDA
    try:
        response = requests.get(
            "https://agmarknet.ceda.ashoka.edu.in/api/commodities",
            timeout=10
        )

        response.raise_for_status()
        result = response.json()

        if not isinstance(result, dict) or not isinstance(result.get("data"), list):
            raise ValueError("Unexpected commodity response format")

        # 3. Save successful response
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(result, f)

        print("COMMODITIES FETCHED AND CACHED")

        return jsonify(
            success=True,
            data=result,
            cached=False
        )

    except (requests.RequestException, ValueError, OSError) as e:
        print("COMMODITY API ERROR:", repr(e))

        return jsonify(
            success=False,
            message="Unable to load crop list. Please try again."
        ), 502

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)