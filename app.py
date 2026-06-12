import os
import sqlite3
import random
import uuid
from flask import Flask, render_template, request, session, jsonify, g
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

app = Flask(__name__)
app.secret_key = os.environ.get('FLASK_SECRET_KEY', os.urandom(24))

# -------------------- Database Setup --------------------
DATABASE = 'vibe_match.db'

def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(exception):
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db():
    db = sqlite3.connect(DATABASE)
    cursor = db.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS songs (
            id INTEGER PRIMARY KEY,
            title TEXT NOT NULL,
            artist TEXT NOT NULL,
            genre TEXT,
            tempo INTEGER,
            production_style TEXT,
            lyrical_themes TEXT,
            era TEXT,
            description TEXT
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            song_id INTEGER NOT NULL,
            liked INTEGER NOT NULL,
            FOREIGN KEY (song_id) REFERENCES songs (id)
        )
    ''')
    
    # Seed data if empty
    cursor.execute('SELECT COUNT(*) FROM songs')
    if cursor.fetchone()[0] == 0:
        seed_data = [
            ("Sunrise Vibes", "The Morning Band", "indie", 85, "lo-fi, analog", "hope, nature", "2010s", "A gentle lo-fi indie track with warm analog textures and hopeful lyrics about new beginnings."),
            ("Neon Nights", "Electra", "electronic", 128, "digital, synth", "party, escapism", "2020s", "Pulsing synthwave anthem perfect for late-night drives under city lights."),
            ("Soul Kitchen", "Vinyl Touch", "r&b", 90, "studio, sample-based", "love, nostalgia", "1970s", "Smooth R&B with a sampled '70s soul hook, reminiscent of old vinyl records."),
            ("Rebel Heart", "The Outcasts", "rock", 140, "live, distorted", "rebellion, youth", "1990s", "Gritty grunge rock track with raw live energy and anti-establishment lyrics."),
            ("Flow State", "Mindwave", "hip-hop", 95, "lo-fi, beat", "focus, meditation", "2010s", "Instrumental lo-fi hip-hop beat layered with meditative chimes and a steady boom-bap."),
            ("Country Roads Revisited", "Dusty Trails", "country", 110, "acoustic, live", "home, journey", "1980s", "Modern take on classic country with fingerpicked guitar and storytelling about the open road."),
            ("Jazz Cats", "Blue Note Revival", "jazz", 130, "live, improvisation", "freedom, creativity", "1960s", "Upbeat jazz quartet showcasing virtuosic improvisation over walking bass lines."),
            ("Midnight Lullaby", "Dreams of Tomorrow", "folk", 72, "acoustic, minimal", "sleep, peace", "2020s", "A delicate fingerstyle guitar lullaby that eases the mind into calm."),
            ("Power Surge", "Voltage", "metal", 180, "distorted, high-gain", "anger, power", "2000s", "Heavy metal onslaught with blistering solos and lyrics about overcoming adversity."),
            ("Summer Daze", "Chill Club", "pop", 105, "digital, polished", "fun, youth", "2010s", "Breezy pop tune with catchy hooks and lyrics about carefree summer days."),
            ("Echoes of Africa", "Tribal Fusion", "electronic", 120, "sample-based, world", "heritage, rhythm", "2000s", "Afro-electronic track blending traditional drum samples with modern synth layers."),
            ("Back to Basics", "The Minimalists", "indie", 95, "lo-fi, bedroom", "simplicity, everyday", "2010s", "DIY bedroom pop that finds beauty in mundane moments."),
            ("Neon Samurai", "Cyber Warriors", "electronic", 140, "synth, retro", "future, technology", "1980s", "Retro-futuristic synthwave with a cinematic '80s action movie feel."),
            ("Heartstrings", "Lucía", "r&b", 82, "ballad, strings", "love, longing", "2020s", "Emotional R&B ballad with lush string arrangements and heartfelt vocals."),
            ("Mountain High", "Summit Sound", "folk", 100, "acoustic, harmony", "adventure, nature", "1970s", "Three-part harmony folk song inspired by the great outdoors."),
            ("Code Break", "Bit Runner", "hip-hop", 88, "digital, 8-bit", "gaming, nostalgia", "2010s", "Chiptune-infused hip-hop that samples classic video game sounds."),
            ("Vintage Vibes", "The Sepias", "jazz", 115, "vinyl, live", "retro, romance", "1920s", "Swing-era inspired jazz piece with a warm vinyl crackle and muted trumpet."),
            ("Phoenix Rising", "Ember Queen", "rock", 150, "arena, anthemic", "resilience, triumph", "2000s", "Stadium rock anthem about rising from the ashes."),
            ("Tropical Night", "Island Groove", "pop", 108, "dance, tropical", "celebration, dance", "2020s", "Tropical house pop song with steel drums and an infectious chorus."),
            ("Lost in Translation", "The Poets", "indie", 78, "spoken word, ambient", "confusion, identity", "2010s", "Atmospheric indie piece blending spoken word poetry with ambient textures."),
        ]
        cursor.executemany('''
            INSERT INTO songs (title, artist, genre, tempo, production_style, lyrical_themes, era, description)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', seed_data)
        db.commit()
    db.close()

# Initialize DB on first request
@app.before_first_request
def setup():
    init_db()

# -------------------- Recommendation Engine --------------------

def get_all_songs():
    db = get_db()
    return db.execute('SELECT * FROM songs').fetchall()

def build_corpus(songs):
    docs = []
    for s in songs:
        text = f"{s['genre']} tempo:{s['tempo']} {s['production_style']} {s['lyrical_themes']} era:{s['era']}"
        docs.append(text.lower())
    return docs

# TF-IDF matrix and vectorizer cached in-memory
vectorizer = None
tfidf_matrix = None
song_ids = []

def update_tfidf():
    global vectorizer, tfidf_matrix, song_ids
    songs = get_all_songs()
    corpus = build_corpus(songs)
    vectorizer = TfidfVectorizer()
    tfidf_matrix = vectorizer.fit_transform(corpus)
    song_ids = [s['id'] for s in songs]

def get_user_id():
    if 'user_id' not in session:
        session['user_id'] = str(uuid.uuid4())
    return session['user_id']

def apply_feedback_bonus(base_scores, song_id, db, user_id):
    # base_scores is a dict song_id -> score
    # Fetch user feedback
    feedback_rows = db.execute('''
        SELECT song_id, liked FROM feedback WHERE user_id = ?
    ''', (user_id,)).fetchall()
    if not feedback_rows:
        return base_scores
    # For each feedback, get its song tags
    feedback_tags = {}
    for f in feedback_rows:
        s = db.execute('SELECT * FROM songs WHERE id = ?', (f['song_id'],)).fetchone()
        if s:
            tags_set = set(s['genre'].split(',') + s['production_style'].split(',') + s['lyrical_themes'].split(',') + [s['era']])
            feedback_tags[f['song_id']] = (tags_set, f['liked'])
    # For each candidate song, compute overlap bonus
    for sid in base_scores:
        s = db.execute('SELECT * FROM songs WHERE id = ?', (sid,)).fetchone()
        if s:
            tags = set(s['genre'].split(',') + s['production_style'].split(',') + s['lyrical_themes'].split(',') + [s['era']])
            bonus = 0.0
            for fid, (ftags, liked) in feedback_tags.items():
                overlap = len(tags & ftags)
                if overlap > 0:
                    bonus += 0.2 * (1 if liked else -1) * (overlap / max(len(tags), len(ftags)))
            base_scores[sid] += bonus
    return base_scores

def recommend(preferences):
    # preferences is a list of selected tag strings from the form
    if vectorizer is None or tfidf_matrix is None:
        update_tfidf()
    # Build query string from preferences
    query = ' '.join(preferences).lower()
    query_vec = vectorizer.transform([query])
    cos_sims = cosine_similarity(query_vec, tfidf_matrix).flatten()
    # Create dict song_id -> score
    scores = {}
    for i, sid in enumerate(song_ids):
        scores[sid] = cos_sims[i]
    
    # Apply feedback bonus
    db = get_db()
    user_id = get_user_id()
    scores = apply_feedback_bonus(scores, None, db, user_id)
    
    # Sort by score descending
    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    # Return top 10
    top_ids = [sid for sid, score in ranked[:10]]
    songs = []
    for sid in top_ids:
        s = db.execute('SELECT * FROM songs WHERE id = ?', (sid,)).fetchone()
        if s:
            songs.append(dict(s))
    return songs

def generate_explanation(song, preferences):
    # Simple template-based explanation
    # Extract key matches
    matched_tags = [p for p in preferences if p.lower() in (song['genre'].lower() + ' ' + song['production_style'].lower() + ' ' + song['lyrical_themes'].lower() + ' ' + song['era'].lower())]
    if matched_tags:
        tag_list = ', '.join(matched_tags[:3])
        return f"Your interest in {tag_list} aligns with this track's {song['genre']} sound from the {song['era']}."
    else:
        return f"This track shares the {song['genre']} vibe you've been exploring."

# -------------------- Routes --------------------
@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        # Gather selected preferences from form
        preferences = request.form.getlist('tags')
        if not preferences:
            return render_template('index.html', error="Please select at least one tag.")
        recommendations = recommend(preferences)
        # Generate explanations for each recommendation
        result_songs = []
        for song in recommendations:
            song['explanation'] = generate_explanation(song, preferences)
            result_songs.append(song)
        return render_template('index.html', songs=result_songs, preferences=preferences)
    # GET: maybe load previous preferences from session? For simplicity, empty.
    return render_template('index.html', songs=None, preferences=[])

@app.route('/feedback', methods=['POST'])
def feedback():
    data = request.get_json()
    song_id = data.get('song_id')
    liked = data.get('liked')  # boolean
    if song_id is None or liked is None:
        return jsonify({'error': 'Invalid data'}), 400
    user_id = get_user_id()
    db = get_db()
    db.execute('INSERT INTO feedback (user_id, song_id, liked) VALUES (?, ?, ?)',
               (user_id, song_id, 1 if liked else 0))
    db.commit()
    return jsonify({'success': True})

@app.route('/community/<int:song_id>')
def community(song_id):
    db = get_db()
    song = db.execute('SELECT * FROM songs WHERE id = ?', (song_id,)).fetchone()
    if not song:
        return jsonify({'error': 'Song not found'}), 404
    # Generate 3 fictional users with similar taste
    # Their taste tags will overlap with song's attributes
    genres = [g.strip() for g in song['genre'].split(',')]
    productions = [p.strip() for p in song['production_style'].split(',')]
    themes = [t.strip() for t in song['lyrical_themes'].split(',')]
    eras = [song['era']]
    all_tags = genres + productions + themes + eras
    
    community = []
    for i in range(3):
        # Pick a subset of these tags
        selected = random.sample(all_tags, min(len(all_tags), random.randint(2, 4)))
        user_name = f"Listener{random.randint(100,999)}"
        # Find songs (other than this one) that match their selected tags
        like_clause = ' OR '.join(['genre LIKE ? OR production_style LIKE ? OR lyrical_themes LIKE ? OR era = ?']*len(selected))
        params = []
        for tag in selected:
            params.extend([f'%{tag}%', f'%{tag}%', f'%{tag}%', tag])
        query = f'''SELECT * FROM songs WHERE id != ? AND ({like_clause}) ORDER BY RANDOM() LIMIT 3'''
        params.insert(0, song_id)
        top_picks = db.execute(query, params).fetchall()
        community.append({
            'user': user_name,
            'taste_tags': selected,
            'picks': [dict(p) for p in top_picks]
        })
    return jsonify(community)

if __name__ == '__main__':
    app.run(debug=True, port=5000)
# works
# works
# hmm
