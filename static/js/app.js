/* -------------------------------------------------------------
 * BigQuery Release Notes Explorer Logic
 * Handles feed fetching, caching, filtering, theme toggle,
 * card selection, and Tweet composer modal management.
 * ------------------------------------------------------------- */

// State Management
let releaseNotes = [];
let selectedNotes = new Set();
let currentFilter = 'all';
let currentSearch = '';
let currentTimePeriod = 'all';

// DOM Elements
const elements = {
    themeToggle: document.getElementById('themeToggle'),
    themeIcon: document.getElementById('themeIcon'),
    refreshBtn: document.getElementById('refreshBtn'),
    refreshIcon: document.getElementById('refreshIcon'),
    cacheText: document.getElementById('cacheText'),
    searchInput: document.getElementById('searchInput'),
    clearSearch: document.getElementById('clearSearch'),
    filterButtons: document.querySelectorAll('.filter-btn'),
    timeRadios: document.querySelectorAll('input[name="timePeriod"]'),
    notesContainer: document.getElementById('notesContainer'),
    skeletonLoader: document.getElementById('skeletonLoader'),
    noResults: document.getElementById('noResults'),
    resetFiltersBtn: document.getElementById('resetFiltersBtn'),
    visibleCount: document.getElementById('visibleCount'),
    totalCount: document.getElementById('totalCount'),
    
    // Counters
    countAll: document.getElementById('count-all'),
    countFeature: document.getElementById('count-Feature'),
    countChange: document.getElementById('count-Change'),
    countAnnouncement: document.getElementById('count-Announcement'),
    countIssue: document.getElementById('count-Issue'),
    countBreaking: document.getElementById('count-Breaking'),
    
    // Bulk Action Bar
    bulkSelectionActions: document.getElementById('bulkSelectionActions'),
    selectionLabel: document.getElementById('selectionLabel'),
    clearSelectionBtn: document.getElementById('clearSelectionBtn'),
    tweetBulkBtn: document.getElementById('tweetBulkBtn'),
    
    // Tweet Modal
    tweetModal: document.getElementById('tweetModal'),
    closeModalBtn: document.getElementById('closeModalBtn'),
    tweetTextarea: document.getElementById('tweetTextarea'),
    charCounter: document.getElementById('charCounter'),
    progressRing: document.getElementById('progressRing'),
    copyTweetBtn: document.getElementById('copyTweetBtn'),
    submitTweetBtn: document.getElementById('submitTweetBtn'),
    
    // Toasts
    toastContainer: document.getElementById('toastContainer')
};

// Progress Ring Configuration
const CIRCUMFERENCE = 2 * Math.PI * 10; // r=10
elements.progressRing.style.strokeDasharray = `${CIRCUMFERENCE} ${CIRCUMFERENCE}`;
elements.progressRing.style.strokeDashoffset = CIRCUMFERENCE;

// Initialize App
document.addEventListener('DOMContentLoaded', () => {
    initTheme();
    fetchNotes(false);
    setupEventListeners();
});

/* -------------------------------------------------------------
 * Theme Management
 * ------------------------------------------------------------- */
function initTheme() {
    const savedTheme = localStorage.getItem('theme') || 'dark';
    if (savedTheme === 'light') {
        document.body.classList.remove('dark-theme');
        document.body.classList.add('light-theme');
        elements.themeIcon.className = 'fa-solid fa-moon';
    } else {
        document.body.classList.remove('light-theme');
        document.body.classList.add('dark-theme');
        elements.themeIcon.className = 'fa-solid fa-sun';
    }
}

function toggleTheme() {
    if (document.body.classList.contains('dark-theme')) {
        document.body.classList.remove('dark-theme');
        document.body.classList.add('light-theme');
        elements.themeIcon.className = 'fa-solid fa-moon';
        localStorage.setItem('theme', 'light');
        showToast('Switched to Light Theme', 'info');
    } else {
        document.body.classList.remove('light-theme');
        document.body.classList.add('dark-theme');
        elements.themeIcon.className = 'fa-solid fa-sun';
        localStorage.setItem('theme', 'dark');
        showToast('Switched to Dark Theme', 'info');
    }
}

/* -------------------------------------------------------------
 * Data Fetching
 * ------------------------------------------------------------- */
async function fetchNotes(force = false) {
    // Show Loading
    setLoadingState(true);
    
    try {
        const url = `/api/notes${force ? '?force=true' : ''}`;
        const response = await fetch(url);
        if (!response.ok) {
            throw new Error(`Server returned HTTP ${response.status}`);
        }
        
        const data = await response.json();
        
        if (data.error && data.notes) {
            showToast(data.error, 'error');
        }
        
        releaseNotes = data.notes || [];
        updateCacheStatus(data.source, data.last_fetched);
        
        // Reset selections on refresh
        selectedNotes.clear();
        updateBulkSelectionUI();
        
        // Render
        renderFiltersAndCounts();
        filterAndRenderNotes();
        
        if (force) {
            showToast('Feed refreshed successfully!', 'success');
        }
    } catch (err) {
        console.error('Error fetching release notes:', err);
        showToast(`Error: ${err.message}`, 'error');
        elements.notesContainer.innerHTML = `
            <div class="no-results">
                <i class="fa-solid fa-circle-exclamation" style="color: var(--color-breaking);"></i>
                <h2>Failed to load release notes</h2>
                <p>${err.message}</p>
                <button class="btn btn-primary" onclick="fetchNotes(true)">Try Again</button>
            </div>
        `;
        elements.skeletonLoader.style.display = 'none';
        elements.notesContainer.style.display = 'block';
    } finally {
        setLoadingState(false);
    }
}

function setLoadingState(isLoading) {
    if (isLoading) {
        elements.refreshIcon.classList.add('spinning');
        elements.refreshBtn.disabled = true;
        elements.skeletonLoader.style.display = 'flex';
        elements.notesContainer.style.display = 'none';
        elements.noResults.style.display = 'none';
    } else {
        elements.refreshIcon.classList.remove('spinning');
        elements.refreshBtn.disabled = false;
        elements.skeletonLoader.style.display = 'none';
        elements.notesContainer.style.display = 'block';
    }
}

function updateCacheStatus(source, timeStr) {
    let sourceLabel = source === 'cache' ? 'Cached' : 'Live';
    if (source === 'cache_fallback') sourceLabel = 'Offline Cache';
    elements.cacheText.textContent = `${sourceLabel}: ${timeStr}`;
}

/* -------------------------------------------------------------
 * Rendering & Filtering Notes
 * ------------------------------------------------------------- */
function renderFiltersAndCounts() {
    // Count types in all fetched notes
    const counts = {
        all: releaseNotes.length,
        Feature: 0,
        Change: 0,
        Announcement: 0,
        Issue: 0,
        Breaking: 0
    };
    
    releaseNotes.forEach(note => {
        if (counts[note.type] !== undefined) {
            counts[note.type]++;
        } else {
            counts.Change++; // fallback
        }
    });
    
    // Update badge numbers
    elements.countAll.textContent = counts.all;
    elements.countFeature.textContent = counts.Feature;
    elements.countChange.textContent = counts.Change;
    elements.countAnnouncement.textContent = counts.Announcement;
    elements.countIssue.textContent = counts.Issue;
    elements.countBreaking.textContent = counts.Breaking;
}

function filterAndRenderNotes() {
    const now = new Date();
    
    const filtered = releaseNotes.filter(note => {
        // 1. Category Filter
        if (currentFilter !== 'all' && note.type !== currentFilter) {
            return false;
        }
        
        // 2. Search query Filter
        if (currentSearch) {
            const query = currentSearch.toLowerCase();
            const typeMatch = note.type.toLowerCase().includes(query);
            const contentMatch = note.content.toLowerCase().includes(query);
            const dateMatch = note.date.toLowerCase().includes(query);
            if (!typeMatch && !contentMatch && !dateMatch) {
                return false;
            }
        }
        
        // 3. Time Filter
        if (currentTimePeriod !== 'all') {
            const noteDate = new Date(note.updated);
            if (isNaN(noteDate.getTime())) return true; // fallback
            
            const diffTime = Math.abs(now - noteDate);
            const diffDays = Math.ceil(diffTime / (1000 * 60 * 60 * 24));
            
            if (currentTimePeriod === '7d' && diffDays > 7) return false;
            if (currentTimePeriod === '30d' && diffDays > 30) return false;
        }
        
        return true;
    });
    
    // Update count labels
    elements.visibleCount.textContent = filtered.length;
    elements.totalCount.textContent = releaseNotes.length;
    
    // Render the cards
    if (filtered.length === 0) {
        elements.notesContainer.style.display = 'none';
        elements.noResults.style.display = 'flex';
    } else {
        elements.notesContainer.style.display = 'flex';
        elements.noResults.style.display = 'none';
        
        elements.notesContainer.innerHTML = filtered.map(note => {
            const isSelected = selectedNotes.has(note.id);
            const typeClass = `type-${note.type.toLowerCase()}`;
            
            return `
                <div class="note-card ${isSelected ? 'selected' : ''}" data-id="${note.id}">
                    <div class="note-select-container">
                        <input type="checkbox" class="card-checkbox" ${isSelected ? 'checked' : ''} data-id="${note.id}">
                    </div>
                    
                    <div class="note-body">
                        <div class="note-meta">
                            <span class="type-pill ${typeClass}">${note.type}</span>
                            <span class="note-date"><i class="fa-regular fa-calendar"></i> ${note.date}</span>
                        </div>
                        <div class="note-text">
                            ${note.content}
                        </div>
                    </div>
                    
                    <div class="note-actions">
                        <button class="btn-tweet-card" title="Tweet this update" data-id="${note.id}">
                            <i class="fa-brands fa-x-twitter"></i>
                        </button>
                    </div>
                </div>
            `;
        }).join('');
        
        // Bind dynamic event listeners to elements inside cards
        bindCardEvents();
    }
}

function bindCardEvents() {
    // Checkboxes
    const checkboxes = elements.notesContainer.querySelectorAll('.card-checkbox');
    checkboxes.forEach(chk => {
        chk.addEventListener('change', (e) => {
            const id = e.target.dataset.id;
            if (e.target.checked) {
                selectedNotes.add(id);
            } else {
                selectedNotes.delete(id);
            }
            // Toggle active card class
            const card = elements.notesContainer.querySelector(`.note-card[data-id="${id}"]`);
            if (card) {
                card.classList.toggle('selected', e.target.checked);
            }
            updateBulkSelectionUI();
        });
    });
    
    // Quick Tweet Action
    const tweetBtns = elements.notesContainer.querySelectorAll('.btn-tweet-card');
    tweetBtns.forEach(btn => {
        btn.addEventListener('click', (e) => {
            e.stopPropagation();
            const id = btn.dataset.id;
            const note = releaseNotes.find(n => n.id === id);
            if (note) {
                openTweetComposer(note);
            }
        });
    });
    
    // Clicking Card body toggles selection (nice UX helper)
    const cards = elements.notesContainer.querySelectorAll('.note-card');
    cards.forEach(card => {
        card.addEventListener('click', (e) => {
            // Avoid triggering when clicking links, checkboxes, or buttons
            if (e.target.tagName === 'A' || e.target.tagName === 'INPUT' || e.target.closest('.btn-tweet-card') || e.target.closest('a')) {
                return;
            }
            const id = card.dataset.id;
            const chk = card.querySelector('.card-checkbox');
            if (chk) {
                chk.checked = !chk.checked;
                // trigger change manually
                chk.dispatchEvent(new Event('change'));
            }
        });
    });
}

/* -------------------------------------------------------------
 * Selection & Bulk Actions
 * ------------------------------------------------------------- */
function updateBulkSelectionUI() {
    const count = selectedNotes.size;
    if (count > 0) {
        elements.selectionLabel.textContent = `${count} update${count > 1 ? 's' : ''} selected`;
        elements.bulkSelectionActions.style.display = 'flex';
    } else {
        elements.bulkSelectionActions.style.display = 'none';
    }
}

function clearSelection() {
    selectedNotes.clear();
    // Update all card checkboxes
    const checkboxes = elements.notesContainer.querySelectorAll('.card-checkbox');
    checkboxes.forEach(chk => chk.checked = false);
    
    const cards = elements.notesContainer.querySelectorAll('.note-card');
    cards.forEach(c => c.classList.remove('selected'));
    
    updateBulkSelectionUI();
    showToast('Selection cleared', 'info');
}

function handleBulkTweet() {
    if (selectedNotes.size === 0) return;
    
    // Retrieve all selected notes in order
    const notesToTweet = releaseNotes.filter(n => selectedNotes.has(n.id));
    
    if (notesToTweet.length === 1) {
        openTweetComposer(notesToTweet[0]);
    } else {
        // Create a thread / composite summary of selected updates
        let draftText = `BigQuery Updates:\n`;
        notesToTweet.forEach((note, idx) => {
            const limit = Math.floor(180 / notesToTweet.length);
            let snip = note.snippet;
            if (snip.length > limit) {
                snip = snip.substring(0, limit).trim() + '...';
            }
            draftText += `\n${idx + 1}. [${note.type}] ${snip}`;
        });
        
        draftText += `\n\n#BigQuery #GoogleCloud`;
        openTweetComposer(null, draftText);
    }
}

/* -------------------------------------------------------------
 * Tweet Composer Modal
 * ------------------------------------------------------------- */
function openTweetComposer(note = null, customText = '') {
    let initialText = '';
    
    if (note) {
        // Smart template for single note
        const title = `BigQuery ${note.type} (${note.date}): `;
        const hashtags = `\n\n#BigQuery #GoogleCloud`;
        const allowedSnippetLen = 280 - title.length - hashtags.length - 10;
        
        let snip = note.snippet;
        if (snip.length > allowedSnippetLen) {
            snip = snip.substring(0, allowedSnippetLen).trim() + "...";
        }
        
        initialText = `${title}${snip}${hashtags}`;
    } else {
        initialText = customText;
    }
    
    elements.tweetTextarea.value = initialText;
    updateCharacterCount();
    
    elements.tweetModal.style.display = 'flex';
    document.body.style.overflow = 'hidden'; // prevent background scrolling
    elements.tweetTextarea.focus();
}

function closeTweetComposer() {
    elements.tweetModal.style.display = 'none';
    document.body.style.overflow = '';
}

function updateCharacterCount() {
    const text = elements.tweetTextarea.value;
    const length = text.length;
    
    elements.charCounter.textContent = `${length} / 280`;
    
    // Check overflow
    if (length > 280) {
        elements.charCounter.classList.add('error');
        elements.submitTweetBtn.classList.add('disabled');
        elements.progressRing.style.stroke = 'var(--color-breaking)';
    } else {
        elements.charCounter.classList.remove('error');
        elements.submitTweetBtn.classList.remove('disabled');
        elements.progressRing.style.stroke = 'var(--tweet-blue)';
    }
    
    // Update progress ring SVG
    const pct = Math.min(length / 280, 1);
    const offset = CIRCUMFERENCE - (pct * CIRCUMFERENCE);
    elements.progressRing.style.strokeDashoffset = offset;
}

function copyTweetText() {
    const text = elements.tweetTextarea.value;
    navigator.clipboard.writeText(text)
        .then(() => {
            showToast('Copied draft to clipboard!', 'success');
        })
        .catch(err => {
            showToast('Failed to copy text', 'error');
        });
}

function submitTweet() {
    const text = elements.tweetTextarea.value;
    if (text.length === 0 || text.length > 280) return;
    
    // Twitter Web Intent URL
    const intentUrl = `https://twitter.com/intent/tweet?text=${encodeURIComponent(text)}`;
    window.open(intentUrl, '_blank', 'noopener,noreferrer');
    
    closeTweetComposer();
    showToast('Redirected to X/Twitter composer', 'success');
}

/* -------------------------------------------------------------
 * Event Listeners Setup
 * ------------------------------------------------------------- */
function setupEventListeners() {
    // Theme
    elements.themeToggle.addEventListener('click', toggleTheme);
    
    // Refresh
    elements.refreshBtn.addEventListener('click', () => fetchNotes(true));
    
    // Search Box
    elements.searchInput.addEventListener('input', (e) => {
        currentSearch = e.target.value;
        if (currentSearch) {
            elements.clearSearch.style.display = 'block';
        } else {
            elements.clearSearch.style.display = 'none';
        }
        filterAndRenderNotes();
    });
    
    elements.clearSearch.addEventListener('click', () => {
        elements.searchInput.value = '';
        currentSearch = '';
        elements.clearSearch.style.display = 'none';
        filterAndRenderNotes();
        elements.searchInput.focus();
    });
    
    // Sidebar Category Buttons
    elements.filterButtons.forEach(btn => {
        btn.addEventListener('click', () => {
            elements.filterButtons.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            
            currentFilter = btn.dataset.type;
            filterAndRenderNotes();
        });
    });
    
    // Time Period Filter
    elements.timeRadios.forEach(radio => {
        radio.addEventListener('change', (e) => {
            currentTimePeriod = e.target.value;
            filterAndRenderNotes();
        });
    });
    
    // Reset Filters Button
    elements.resetFiltersBtn.addEventListener('click', resetAllFilters);
    
    // Bulk Actions
    elements.clearSelectionBtn.addEventListener('click', clearSelection);
    elements.tweetBulkBtn.addEventListener('click', handleBulkTweet);
    
    // Modal controls
    elements.closeModalBtn.addEventListener('click', closeTweetComposer);
    elements.tweetModal.addEventListener('click', (e) => {
        if (e.target === elements.tweetModal) {
            closeTweetComposer();
        }
    });
    
    elements.tweetTextarea.addEventListener('input', updateCharacterCount);
    elements.copyTweetBtn.addEventListener('click', copyTweetText);
    elements.submitTweetBtn.addEventListener('click', submitTweet);
}

function resetAllFilters() {
    elements.searchInput.value = '';
    currentSearch = '';
    elements.clearSearch.style.display = 'none';
    
    elements.filterButtons.forEach(b => b.classList.remove('active'));
    document.querySelector('.filter-btn[data-type="all"]').classList.add('active');
    currentFilter = 'all';
    
    elements.timeRadios.forEach(radio => {
        if (radio.value === 'all') {
            radio.checked = true;
            currentTimePeriod = 'all';
        }
    });
    
    filterAndRenderNotes();
    showToast('Filters reset', 'info');
}

/* -------------------------------------------------------------
 * Toast Notifications
 * ------------------------------------------------------------- */
function showToast(message, type = 'info') {
    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    
    let icon = 'fa-circle-info';
    if (type === 'success') icon = 'fa-circle-check';
    if (type === 'error') icon = 'fa-circle-exclamation';
    
    toast.innerHTML = `
        <i class="fa-solid ${icon}"></i>
        <span>${message}</span>
    `;
    
    elements.toastContainer.appendChild(toast);
    
    // Fade out after 4 seconds
    setTimeout(() => {
        toast.classList.add('fade-out');
        // Remove from DOM when fade out animation ends
        toast.addEventListener('animationend', () => {
            toast.remove();
        });
    }, 4000);
}
