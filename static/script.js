let lastPreferences = [];

// Handle form submit via AJAX
const form = document.getElementById('preferences-form');
const resultsArea = document.getElementById('results-area');
const loadingIndicator = document.getElementById('loading-indicator');

form.addEventListener('submit', function(e) {
    e.preventDefault();
    const formData = new FormData(this);
    lastPreferences = Array.from(formData.getAll('tags'));
    
    // Show loading skeleton, hide results
    loadingIndicator.style.display = '';
    resultsArea.style.display = 'none';
    
    fetch('/', {
        method: 'POST',
        body: formData
    })
    .then(response => response.text())
    .then(html => {
        const parser = new DOMParser();
        const doc = parser.parseFromString(html, 'text/html');
        const newResults = doc.getElementById('results-area');
        if (newResults) {
            resultsArea.innerHTML = newResults.innerHTML;
        }
        // Hide loading, show results
        loadingIndicator.style.display = 'none';
        resultsArea.style.display = '';
        // Smooth scroll to results
        resultsArea.scrollIntoView({ behavior: 'smooth', block: 'start' });
    })
    .catch(err => {
        console.error('Error:', err);
        loadingIndicator.style.display = 'none';
        resultsArea.style.display = '';
    });
});

// Send thumbs feedback and refresh results
function sendFeedback(songId, liked) {
    fetch('/feedback', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ song_id: songId, liked: liked })
    })
    .then(res => res.json())
    .then(data => {
        if (data.success) {
            // Re-submit last preferences to re-rank
            const reFormData = new FormData();
            lastPreferences.forEach(tag => reFormData.append('tags', tag));
            // Show loading again
            loadingIndicator.style.display = '';
            resultsArea.style.display = 'none';
            fetch('/', {
                method: 'POST',
                body: reFormData
            })
            .then(res => res.text())
            .then(html => {
                const parser = new DOMParser();
                const doc = parser.parseFromString(html, 'text/html');
                const newResults = doc.getElementById('results-area');
                if (newResults) {
                    resultsArea.innerHTML = newResults.innerHTML;
                }
                loadingIndicator.style.display = 'none';
                resultsArea.style.display = '';
                resultsArea.scrollIntoView({ behavior: 'smooth', block: 'start' });
            });
        }
    })
    .catch(err => console.error('Feedback error:', err));
}

// Community modal
function showCommunity(songId) {
    fetch(`/community/${songId}`)
        .then(res => res.json())
        .then(data => {
            const list = document.getElementById('community-list');
            list.innerHTML = '';
            data.forEach(user => {
                const userDiv = document.createElement('div');
                userDiv.className = 'community-user';
                const tasteStr = user.taste_tags.join(', ');
                userDiv.innerHTML = `
                    <h4>${user.user}</h4>
                    <p>Taste: ${tasteStr}</p>
                    <div class="community-picks">
                        <strong>Top Picks:</strong>
                        <ul>
                            ${user.picks.map(p => `<li>${p.title} by ${p.artist}</li>`).join('')}
                        </ul>
                    </div>
                `;
                list.appendChild(userDiv);
            });
            document.getElementById('community-modal').style.display = 'block';
        })
        .catch(err => console.error('Community error:', err));
}

function closeModal() {
    document.getElementById('community-modal').style.display = 'none';
}

// Close modal when clicking outside
document.getElementById('community-modal').addEventListener('click', function(e) {
    if (e.target === this) {
        closeModal();
    }
});
