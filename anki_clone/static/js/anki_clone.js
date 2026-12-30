(() => {
    let currentCard = null;
    let activeDeckId = null;
    let browseCards = [];
    let browseIndex = 0;
    let browseDeckName = '';
    let isBrowseMode = false;
    let activeDeckPrompt = '';
    let activeIncludeLegacy = false;
    let activeAcronymOnly = false;
    let studiedCount = 0;
    let studyCounts = null;
    let isSubmittingRating = false;
    let schedulingDebugEnabled = false;
    let editingDeckId = null;
    let pendingWords = null;
    const responseCache = {};

    const apiUrls = {
        decks: document.body.dataset.decksUrl,
        cards: document.body.dataset.cardsUrl,
        settings: document.body.dataset.settingsUrl
    };
    const promptToken = document.body.dataset.promptToken;
    const deckUrl = (deckId) => `${apiUrls.decks}/${encodeURIComponent(deckId)}`;
    const studyUrl = (deckId) => `${deckUrl(deckId)}/study`;
    const browseUrl = (deckId) => `${deckUrl(deckId)}/browse`;

    const fileInput = document.getElementById('fileInput');
    const uploadDropZone = document.getElementById('uploadDropZone');
    const uploadSection = document.getElementById('uploadSection');
    const deckMenu = document.getElementById('deckMenu');
    const deckList = document.getElementById('deckList');
    const menuStatus = document.getElementById('menuStatus');
    const editorTitle = document.getElementById('editorTitle');
    const deckNameInput = document.getElementById('deckNameInput');
    const deckPromptInput = document.getElementById('deckPromptInput');
    const defaultDeckPrompt = deckPromptInput.value;
    const selectedFileLabel = document.getElementById('selectedFileLabel');
    const editorStatus = document.getElementById('editorStatus');
    const saveDeckBtn = document.getElementById('saveDeckBtn');
    const statsBar = document.getElementById('statsBar');
    const browsePaneActions = document.getElementById('browsePaneActions');
    const browseCardList = document.getElementById('browseCardList');
    const cardWrapper = document.getElementById('cardWrapper');
    const controlsSection = document.getElementById('controlsSection');
    const browseControls = document.getElementById('browseControls');
    const browsePrevBtn = document.getElementById('browsePrevBtn');
    const browseNextBtn = document.getElementById('browseNextBtn');
    const browseFillMissingBtn = document.getElementById('browseFillMissingBtn');
    const browseBulkStatus = document.getElementById('browseBulkStatus');
    const browseBackBtn = document.getElementById('browseBackBtn');
    const browsePosition = document.getElementById('browsePosition');
    const completionSection = document.getElementById('completionSection');
    const completionText = document.getElementById('completionText');
    const studyStatus = document.getElementById('studyStatus');
    const scheduleDebugPanel = document.getElementById('scheduleDebugPanel');
    const scheduleDebugDetails = document.getElementById('scheduleDebugDetails');
    const flashcard = document.getElementById('flashcard');

    const frontText = document.getElementById('frontText');
    const frontTags = document.getElementById('frontTags');
    const backTerm = document.getElementById('backTerm');
    const aiOutput = document.getElementById('aiOutput');
    const modelBadge = document.getElementById('modelBadge');
    const sourcesSection = document.getElementById('sourcesSection');
    const sourcesList = document.getElementById('sourcesList');
    const remainingCountEl = document.getElementById('remainingCount');
    const studiedCountEl = document.getElementById('studiedCount');
    const currentDeckNameEl = document.getElementById('currentDeckName');

    const showBtn = document.getElementById('showBtn');
    const ratingBtns = [
        document.getElementById('againBtn'),
        document.getElementById('hardBtn'),
        document.getElementById('goodBtn'),
        document.getElementById('easyBtn')
    ];

    const ratingActions = ['again', 'hard', 'good', 'easy'];
    document.getElementById('createDeckBtn').addEventListener('click', () => openDeckEditor());
    document.getElementById('cancelEditorBtn').addEventListener('click', closeDeckEditor);
    document.getElementById('returnToDeckMenuBtn').addEventListener('click', returnToDeckMenu);
    document.getElementById('completionBackBtn').addEventListener('click', returnToDeckMenu);
    document.getElementById('showBtn').addEventListener('click', () => flipCard());
    document.getElementById('rerunQueryBtn').addEventListener('click', rerunQuery);
    flashcard.addEventListener('click', flipCard);
    browsePrevBtn.addEventListener('click', () => showBrowseCard(browseIndex - 1));
    browseNextBtn.addEventListener('click', () => showBrowseCard(browseIndex + 1));
    browseFillMissingBtn.addEventListener('click', retrieveMissingBrowseBacks);
    browseBackBtn.addEventListener('click', returnToDeckMenu);
    browseCardList.addEventListener('click', (event) => {
        if (!(event.target instanceof Element)) return;
        const button = event.target.closest('button[data-card-index]');
        if (!button) return;
        const index = Number(button.dataset.cardIndex);
        if (Number.isInteger(index)) showBrowseCard(index);
    });
    saveDeckBtn.addEventListener('click', saveDeck);
    ratingBtns.forEach((button, index) => {
        button.addEventListener('click', () => handleRating(ratingActions[index]));
    });
    deckList.addEventListener('click', (event) => {
        if (!(event.target instanceof Element)) return;
        const button = event.target.closest('button[data-action]');
        if (!button) return;

        const deckId = Number(button.dataset.deckId);
        if (!Number.isInteger(deckId)) return;
        if (button.dataset.action === 'start') {
            const deckItem = button.closest('.deck-item');
            const includeLegacy = deckItem
                ?.querySelector('[data-include-legacy]')?.checked ?? false;
            const acronymOnly = deckItem
                ?.querySelector('[data-acronym-only]')?.checked ?? false;
            startDeck(deckId, includeLegacy, acronymOnly);
        }
        if (button.dataset.action === 'browse') browseDeck(deckId);
        if (button.dataset.action === 'edit') editDeck(deckId);
    });
    fileInput.addEventListener('change', () => {
        const file = fileInput.files[0];
        if (file) readDeckFile(file);
        fileInput.value = '';
    });

    uploadDropZone.addEventListener('click', (event) => {
        if (event.target !== fileInput) fileInput.click();
    });

    uploadDropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        uploadDropZone.classList.add('is-dragging');
    });

    uploadDropZone.addEventListener('dragleave', () => {
        uploadDropZone.classList.remove('is-dragging');
    });

    uploadDropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        uploadDropZone.classList.remove('is-dragging');
        if (e.dataTransfer.files.length > 0) {
            readDeckFile(e.dataTransfer.files[0]);
        }
    });

    function readDeckFile(file) {
        pendingWords = null;
        saveDeckBtn.disabled = true;
        selectedFileLabel.textContent = `Reading ${file.name}...`;
        const reader = new FileReader();
        reader.onload = function(event) {
            const text = String(event.target.result || '');
            const lines = text.split(/\r?\n/).map(line => line.trim()).filter(line => line.length > 0);
            const words = lines.map(line => {
                const parts = line.split(/\t|\s-\s/);
                return {
                    front: parts[0].trim(),
                    note: parts.length > 1 ? parts.slice(1).join(' - ').trim() : ''
                };
            }).filter(word => word.front);

            if (words.length === 0) {
                selectedFileLabel.textContent = 'The selected file has no words. Choose a non-empty text file.';
                return;
            }

            pendingWords = words;
            selectedFileLabel.textContent = `${file.name}: ${words.length} word${words.length === 1 ? '' : 's'} ready.`;
            saveDeckBtn.textContent = editingDeckId === null ? 'Save deck' : 'Add words';
            saveDeckBtn.disabled = false;
        };
        reader.onerror = () => {
            selectedFileLabel.textContent = `Could not read ${file.name}. Please choose another file.`;
        };
        reader.readAsText(file);
    }

    async function loadDecks() {
        menuStatus.textContent = 'Loading decks...';
        deckList.innerHTML = '';
        try {
            const response = await fetch(apiUrls.decks);
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            const data = await response.json();
            renderDecks(data.decks || []);
            menuStatus.textContent = '';
        } catch (err) {
            menuStatus.textContent = `Could not load decks: ${err.message}`;
        }
    }

    function renderDecks(decks) {
        if (decks.length === 0) {
            deckList.innerHTML = '<p class="deck-count">No decks yet. Create one and upload a text file to get started.</p>';
            return;
        }

        deckList.innerHTML = decks.map(deck => `
            <article class="deck-item">
                <div>
                    <span class="deck-name">${escapeHtml(deck.name)}</span>
                    <span class="deck-count">${deck.word_count} word${deck.word_count === 1 ? '' : 's'}</span>
                </div>
                <div class="deck-actions">
                    ${deck.legacy_count > 0 ? `
                        <label class="deck-option-toggle legacy-toggle">
                            <input type="checkbox" data-include-legacy aria-label="Include LEGACY cards in study session for ${escapeHtml(deck.name)}">
                            Include LEGACY (${deck.legacy_count})
                        </label>
                    ` : ''}
                    <label class="deck-option-toggle acronym-toggle">
                        <input type="checkbox" data-acronym-only aria-label="Use acronyms as card fronts in study session for ${escapeHtml(deck.name)}">
                        Acronym only
                    </label>
                    <button class="btn btn-good" type="button" data-action="start" data-deck-id="${deck.id}">Start</button>
                    <button class="btn btn-show" type="button" data-action="browse" data-deck-id="${deck.id}">Browse</button>
                    <a class="btn btn-show" href="${deckUrl(deck.id)}/export">Export JSON</a>
                    <button class="btn btn-show" type="button" data-action="edit" data-deck-id="${deck.id}">Update word list</button>
                </div>
            </article>
        `).join('');
    }

    function openDeckEditor(deck = null) {
        editingDeckId = deck ? deck.id : null;
        pendingWords = deck ? deck.words : null;
        deckNameInput.value = deck ? deck.name : '';
        deckPromptInput.value = deck ? deck.prompt : defaultDeckPrompt;
        editorTitle.textContent = deck ? 'Add words to deck' : 'Create deck';
        selectedFileLabel.textContent = deck
            ? `This deck has ${deck.words.length} words. Edit the prompt and save, or upload a text file to add words; existing words and their notes are kept.`
            : 'One word per line. Tags use **TAG**; optional notes can follow a tab or " - ".';
        editorStatus.textContent = '';
        fileInput.value = '';
        saveDeckBtn.disabled = !deck;
        saveDeckBtn.textContent = 'Save deck';
        deckMenu.style.display = 'none';
        uploadSection.style.display = 'block';
    }

    function closeDeckEditor() {
        uploadSection.style.display = 'none';
        deckMenu.style.display = 'block';
        editorStatus.textContent = '';
    }

    async function editDeck(deckId) {
        menuStatus.textContent = 'Loading deck...';
        try {
            const response = await fetch(deckUrl(deckId));
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
            menuStatus.textContent = '';
            openDeckEditor(data);
        } catch (err) {
            menuStatus.textContent = `Could not load deck: ${err.message}`;
        }
    }

    async function saveDeck() {
        const name = deckNameInput.value.trim();
        if (!name) {
            editorStatus.textContent = 'Enter a deck name.';
            return;
        }
        if (editingDeckId === null && (!pendingWords || pendingWords.length === 0)) {
            editorStatus.textContent = 'Choose a text file with at least one word.';
            return;
        }

        saveDeckBtn.disabled = true;
        editorStatus.textContent = 'Saving deck...';
        const isUpdate = editingDeckId !== null;
        try {
            const response = await fetch(isUpdate ? deckUrl(editingDeckId) : apiUrls.decks, {
                method: isUpdate ? 'PUT' : 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    name,
                    words: pendingWords || [],
                    prompt: deckPromptInput.value
                })
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
            uploadSection.style.display = 'none';
            deckMenu.style.display = 'block';
            await loadDecks();
            if (!menuStatus.textContent) {
                menuStatus.textContent = isUpdate
                    ? data.added_count
                        ? `Added ${data.added_count} new word${data.added_count === 1 ? '' : 's'}; existing words were kept and duplicates skipped.`
                        : `Saved "${data.name}". No new words were added.`
                    : `Created "${data.name}" with ${data.word_count} words.`;
            }
        } catch (err) {
            editorStatus.textContent = `Could not save deck: ${err.message}`;
            saveDeckBtn.disabled = false;
        }
    }

    async function startDeck(deckId, includeLegacy = false, acronymOnly = false) {
        menuStatus.textContent = 'Loading deck...';
        schedulingDebugEnabled = localStorage.getItem('anki_debug_mode') === 'true';
        const query = new URLSearchParams({
            include_legacy: String(includeLegacy),
            acronym_only: String(acronymOnly)
        });
        if (schedulingDebugEnabled) query.set('debug', '1');
        try {
            const response = await fetch(`${studyUrl(deckId)}?${query}`);
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
            startSession(data, includeLegacy, acronymOnly);
        } catch (err) {
            menuStatus.textContent = `Could not start deck: ${err.message}`;
        }
    }

    async function browseDeck(deckId) {
        menuStatus.textContent = 'Loading cards...';
        schedulingDebugEnabled = localStorage.getItem('anki_debug_mode') === 'true';
        const model = localStorage.getItem('gemini_model') || 'gemma-4-26b-a4b-it';
        const grounding = localStorage.getItem('gemini_grounding') === 'true' && !model.startsWith('gemma-');
        const query = new URLSearchParams({
            model,
            grounding: String(grounding)
        });
        if (schedulingDebugEnabled) query.set('debug', '1');
        try {
            const response = await fetch(`${browseUrl(deckId)}?${query}`);
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
            startBrowsing(data);
        } catch (err) {
            menuStatus.textContent = `Could not browse deck: ${err.message}`;
        }
    }

    function startSession(study, includeLegacy, acronymOnly) {
        isBrowseMode = false;
        browseCards = [];
        browseDeckName = '';
        activeDeckId = study.deck.id;
        activeDeckPrompt = study.deck.prompt;
        activeIncludeLegacy = includeLegacy;
        activeAcronymOnly = acronymOnly;
        studyCounts = study.counts;
        studiedCount = 0;
        currentCard = null;
        currentDeckNameEl.textContent = study.deck.name;
        deckMenu.style.display = 'none';
        uploadSection.style.display = 'none';
        completionSection.style.display = 'none';
        statsBar.style.display = 'flex';
        browsePaneActions.style.display = 'none';
        browseCardList.style.display = 'none';
        cardWrapper.style.display = 'block';
        controlsSection.style.display = 'grid';
        browseControls.style.display = 'none';
        studyStatus.textContent = '';
        updateStats();
        showNextCard(study);
    }

    function startBrowsing(deck) {
        isBrowseMode = true;
        activeDeckId = deck.deck.id;
        browseCards = deck.cards;
        browseIndex = 0;
        browseDeckName = deck.deck.name;
        activeDeckPrompt = deck.deck.prompt;
        currentCard = null;
        studyCounts = null;
        currentDeckNameEl.textContent = deck.deck.name;
        deckMenu.style.display = 'none';
        uploadSection.style.display = 'none';
        completionSection.style.display = 'none';
        statsBar.style.display = 'none';
        browsePaneActions.style.display = 'flex';
        browseCardList.style.display = 'flex';
        cardWrapper.style.display = 'block';
        controlsSection.style.display = 'none';
        browseControls.style.display = 'grid';
        studyStatus.textContent = '';
        browseBulkStatus.textContent = '';
        showBrowseCard(0);
    }

    function renderBrowseCardList() {
        browseCardList.innerHTML = browseCards.map((card, index) => `
            <button
                class="browse-card-item${card.has_back ? '' : ' is-missing-back'}${index === browseIndex ? ' is-current' : ''}"
                type="button"
                data-card-index="${index}"
                aria-current="${index === browseIndex}"
                aria-label="${escapeHtml(card.front)}${card.has_back ? ', back saved' : ', missing back'}">
                <span class="browse-card-front">${escapeHtml(card.front)}</span>
                <span class="browse-card-status">${card.has_back ? 'Back saved' : 'Missing back'}</span>
            </button>
        `).join('');
    }

    function markBrowseCardBackSaved(front, explanation) {
        if (!isBrowseMode) return;
        const card = browseCards.find(item => item.front === front);
        if (!card || card.has_back) return;
        card.has_back = true;
        card.back = explanation.text;
        card.sources = explanation.sources || [];
        if (currentCard?.front === front) {
            currentCard.savedExplanation = {
                text: card.back,
                sources: card.sources
            };
        }
        renderBrowseCardList();
    }

    function showBrowseCard(index) {
        if (index < 0 || index >= browseCards.length) return;
        browseIndex = index;
        const card = browseCards[browseIndex];
        renderBrowseCardList();
        const savedExplanation = card.has_back
            ? { text: card.back, sources: card.sources || [] }
            : null;
        currentCard = {
            front: card.front,
            customNote: card.note || null,
            tags: card.tags || [],
            savedExplanation
        };
        flashcard.classList.remove('flipped');
        cardWrapper.classList.remove('is-flipped');
        renderCardFront(currentCard);
        if (savedExplanation) {
            renderResult(savedExplanation);
        } else {
            aiOutput.innerHTML = 'Flip card to generate explanation...';
            sourcesSection.style.display = 'none';
            sourcesList.innerHTML = '';
        }
        studyStatus.textContent = '';
        browsePosition.textContent = `${browseIndex + 1} / ${browseCards.length} - ${browseDeckName}`;
        browsePrevBtn.disabled = browseIndex === 0;
        browseNextBtn.disabled = browseIndex === browseCards.length - 1;
        renderSchedulingDebug(card.scheduling || null);
    }

    function returnToDeckMenu() {
        currentCard = null;
        activeDeckId = null;
        browseCards = [];
        browseDeckName = '';
        activeDeckPrompt = '';
        activeIncludeLegacy = false;
        activeAcronymOnly = false;
        isBrowseMode = false;
        browseBulkStatus.textContent = '';
        studyCounts = null;
        renderSchedulingDebug(null);
        flashcard.classList.remove('flipped');
        cardWrapper.classList.remove('is-flipped');
        cardWrapper.style.display = 'none';
        controlsSection.style.display = 'none';
        browseControls.style.display = 'none';
        browsePaneActions.style.display = 'none';
        browseCardList.style.display = 'none';
        studyStatus.textContent = '';
        statsBar.style.display = 'none';
        completionSection.style.display = 'none';
        uploadSection.style.display = 'none';
        deckMenu.style.display = 'block';
        loadDecks();
    }

    loadDecks();

    function showNextCard(study) {
        studyCounts = study.counts;
        browseControls.style.display = 'none';
        renderSchedulingDebug(study.card ? study.card.scheduling : null);
        if (!study.card) {
            currentCard = null;
            cardWrapper.style.display = 'none';
            controlsSection.style.display = 'none';
            completionSection.style.display = 'flex';
            completionText.textContent = study.counts.remaining === 0
                ? 'You have reviewed all the cards due in this deck.'
                : 'No cards are available right now. Come back when the next learning step is due.';
            updateStats();
            return;
        }

        currentCard = {
            front: study.card.front,
            scheduleFront: study.card.schedule_front || study.card.front,
            customNote: study.card.note || null,
            tags: study.card.tags || []
        };
        flashcard.classList.remove('flipped');
        cardWrapper.classList.remove('is-flipped');
        cardWrapper.style.display = 'block';
        controlsSection.style.display = 'grid';
        renderCardFront(currentCard);
        aiOutput.innerHTML = 'Flip card to generate explanation...';
        sourcesSection.style.display = 'none';
        sourcesList.innerHTML = '';
        studyStatus.textContent = '';

        showBtn.style.display = 'block';
        ratingBtns.forEach(btn => btn.style.display = 'none');
        updateStats();
    }

    function renderCardFront(card) {
        frontText.textContent = card.front;
        backTerm.textContent = card.scheduleFront || card.front;
        frontTags.replaceChildren();
        for (const tag of card.tags) {
            const badge = document.createElement('span');
            badge.className = 'card-tag';
            badge.textContent = tag;
            frontTags.append(badge);
        }
        frontTags.style.display = card.tags.length ? 'flex' : 'none';
    }

    function renderSchedulingDebug(info) {
        scheduleDebugPanel.style.display = schedulingDebugEnabled && info ? 'block' : 'none';
        scheduleDebugDetails.replaceChildren();
        if (!schedulingDebugEnabled || !info) return;

        const fields = [
            ['Queue', info.queue],
            ['Card type', info.card_type],
            ['Due', info.due],
            ['Interval', `${info.interval_days} days`],
            ['Ease factor', info.ease_factor],
            ['Learning steps remaining', info.learning_steps_remaining],
            ['Steps scheduled today', info.steps_scheduled_today],
            ['Repetitions', info.repetitions],
            ['Lapses', info.lapses],
            ['Created (UTC)', info.created_at]
        ];
        for (const [label, value] of fields) {
            if (value === null || value === undefined) continue;
            const term = document.createElement('dt');
            const description = document.createElement('dd');
            term.textContent = label;
            description.textContent = value;
            scheduleDebugDetails.append(term, description);
        }
    }

    function flipCard(event) {
        if (event && (event.target.tagName === 'BUTTON' || event.target.tagName === 'A')) {
            return;
        }
        if (window.getSelection()?.toString()) return;

        flashcard.classList.toggle('flipped');
        const isFlipped = flashcard.classList.contains('flipped');
        cardWrapper.classList.toggle('is-flipped', isFlipped);

        showBtn.style.display = isFlipped || isBrowseMode ? 'none' : 'block';
        ratingBtns.forEach(btn => btn.style.display = !isBrowseMode && isFlipped ? 'block' : 'none');

        if (isFlipped && currentCard && (!isBrowseMode || !currentCard.savedExplanation)) {
            fetchExplanation(currentCard, false);
        }
    }

    function rerunQuery(event) {
        event.stopPropagation();
        if (currentCard) {
            fetchExplanation(currentCard, true);
        }
    }

    async function retrieveMissingBrowseBacks() {
        if (!isBrowseMode || browseFillMissingBtn.disabled) return;

        const cards = browseCards.filter(card => !card.has_back);
        if (cards.length === 0) {
            browseBulkStatus.textContent = 'All cards already have saved backs.';
            return;
        }
        let cachedCount = 0;
        let retrievedCount = 0;
        let failedCount = 0;
        let missingApiKey = false;
        browseFillMissingBtn.disabled = true;
        browsePrevBtn.disabled = true;
        browseNextBtn.disabled = true;
        browseBackBtn.disabled = true;

        try {
            for (let index = 0; index < cards.length; index++) {
                browseBulkStatus.textContent = `Checking card ${index + 1} of ${cards.length}...`;
                const card = cards[index];
                const result = await fetchExplanation({
                    ...card,
                    customNote: card.note || null
                }, false, false);
                if (result === 'cached') {
                    cachedCount++;
                } else if (result === 'generated') {
                    retrievedCount++;
                } else {
                    failedCount++;
                    if (result === 'missing-api-key') missingApiKey = true;
                }
            }
            browseBulkStatus.textContent = `Finished: ${retrievedCount} back${retrievedCount === 1 ? '' : 's'} retrieved, ${cachedCount} already cached, ${failedCount} failed.${missingApiKey ? ' Add your API key in Settings to retrieve uncached backs.' : ''}`;
        } catch (err) {
            browseBulkStatus.textContent = `Could not retrieve missing backs: ${err.message}`;
        } finally {
            browseFillMissingBtn.disabled = false;
            browsePrevBtn.disabled = browseIndex === 0;
            browseNextBtn.disabled = browseIndex === browseCards.length - 1;
            browseBackBtn.disabled = false;
        }
    }

    async function fetchExplanation(card, forceRefresh = false, renderOutput = true) {
        const apiKey = localStorage.getItem('gemini_api_key')?.trim();
        const model = localStorage.getItem('gemini_model') || 'gemma-4-26b-a4b-it';
        const useGrounding = localStorage.getItem('gemini_grounding') === 'true' && !model.startsWith('gemma-');
        const cacheFront = card.scheduleFront || card.front;
        const customNote = card.customNote || card.note;
        const prompt = activeDeckPrompt.replaceAll(promptToken, cacheFront)
            + (customNote ? `\n\nAdditional card note: ${customNote}` : '');
        const cacheKey = `${model}|${useGrounding}|${prompt}`;

        modelBadge.textContent = `${model}${useGrounding ? ' + Google Search' : ''}`;

        if (!forceRefresh && responseCache[cacheKey]) {
            if (renderOutput) renderResult(responseCache[cacheKey]);
            return 'cached';
        }

        if (!forceRefresh) {
            try {
                const cardRes = await fetch(apiUrls.cards, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        front: cacheFront,
                        prompt,
                        model,
                        grounding: useGrounding
                    })
                });
                if (!cardRes.ok) {
                    throw new Error(`Database card lookup failed: HTTP ${cardRes.status}`);
                }
                const cardData = await cardRes.json();

                if (cardData.found) {
                    const resultObj = { text: cardData.back, sources: cardData.sources || [] };
                    responseCache[cacheKey] = resultObj;
                    markBrowseCardBackSaved(cacheFront, resultObj);
                    if (renderOutput) renderResult(resultObj);
                    return 'cached';
                }
            } catch (err) {
                if (renderOutput) {
                    aiOutput.innerHTML = `<span class="error-message"><strong>Database Cache Error:</strong> ${escapeHtml(err.message)}</span>`;
                }
            }
        }

        if (!apiKey) {
            if (renderOutput) {
                aiOutput.innerHTML = `<span class="warning-message">Add your API key on the <a class="settings-inline-link" href="${apiUrls.settings}">Settings page</a> first.</span>`;
            }
            return 'missing-api-key';
        }

        if (renderOutput) {
            aiOutput.innerHTML = `<span class="spinner"></span> Querying <strong>${model}</strong> for "${escapeHtml(cacheFront)}"...`;
            sourcesSection.style.display = 'none';
            sourcesList.innerHTML = '';
        }

        const payload = {
            contents: [{
                parts: [{ text: prompt }]
            }]
        };

        // Disable heavy thinking overhead on Gemma 4 for fast flashcard flips
        if (model.startsWith('gemma-4')) {
            payload.generationConfig = {
                thinkingConfig: { thinkingLevel: "minimal" }
            };
        }

        // Only attach google_search tool when explicitly enabled on non-Gemma models
        if (useGrounding) {
            payload.tools = [{ google_search: {} }];
        }

        try {
            const response = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'x-goog-api-key': apiKey
                },
                body: JSON.stringify(payload)
            });

            const data = await response.json();

            if (!response.ok) {
                const errMsg = data?.error?.message || `HTTP ${response.status}`;
                throw new Error(errMsg);
            }

            const candidate = data.candidates?.[0];
            const parts = candidate?.content?.parts || [];
            // Filter out any thought blocks if returned, keeping the final text response
            const text = parts
                .filter(p => !p.thought && typeof p.text === 'string')
                .map(p => p.text)
                .join('\n')
                .trim() || 'No response text returned.';

            const chunks = candidate?.groundingMetadata?.groundingChunks || [];
            const sources = chunks
                .filter(c => c.web && c.web.uri)
                .map(c => ({ title: c.web.title || c.web.uri, uri: c.web.uri }));

            const resultObj = { text, sources };
            let saveError = null;

            try {
                const saveRes = await fetch(apiUrls.cards, {
                    method: 'PUT',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        front: cacheFront,
                        prompt,
                        model,
                        grounding: useGrounding,
                        back: text,
                        sources
                    })
                });
                if (!saveRes.ok) {
                    const saveData = await saveRes.json().catch(() => ({}));
                    throw new Error(saveData.error || `HTTP ${saveRes.status}`);
                }
            } catch (err) {
                saveError = err.message;
            }

            responseCache[cacheKey] = resultObj;
            if (renderOutput) renderResult(resultObj);
            if (saveError && renderOutput) {
                aiOutput.insertAdjacentHTML(
                    'beforeend',
                    `<p class="error-message"><strong>Database Save Error:</strong> ${escapeHtml(saveError)}</p>`
                );
            }
            return saveError ? 'save-failed' : 'generated';

        } catch (err) {
            if (renderOutput) {
                aiOutput.innerHTML = `<span class="error-message"><strong>AI Request Error:</strong> ${escapeHtml(err.message)}</span>`;
            }
            return 'failed';
        }
    }

    function renderResult(resultObj) {
        aiOutput.innerHTML = formatBasicMarkdown(resultObj.text);

        if (resultObj.sources && resultObj.sources.length > 0) {
            sourcesList.innerHTML = resultObj.sources
                .map(s => `<a href="${escapeHtml(s.uri)}" target="_blank" rel="noopener noreferrer">${escapeHtml(s.title)} ↗</a>`)
                .join('');
            sourcesSection.style.display = 'block';
        } else {
            sourcesSection.style.display = 'none';
        }
    }

    function formatBasicMarkdown(md) {
        let html = escapeHtml(md);
        // Bold **text**
        html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
        // Italic *text*
        html = html.replace(/\*(.+?)\*/g, '<em>$1</em>');
        // Inline code `code`
        html = html.replace(/`([^`]+)`/g, '<code>$1</code>');
        // Bullet points
        html = html.replace(/^\s*[-*]\s+(.+)$/gm, '<li>$1</li>');
        html = html.replace(/(<li>.*<\/li>)/gs, '<ul>$1</ul>');
        // Line breaks to paragraphs
        html = html.replace(/\n\n+/g, '</p><p>');
        html = html.replace(/\n/g, '<br>');
        return `<p>${html}</p>`;
    }

    function escapeHtml(str) {
        return String(str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    async function handleRating(rating) {
        if (isBrowseMode || !currentCard || isSubmittingRating) return;
        const ease = { again: 1, hard: 2, good: 3, easy: 4 }[rating];
        if (!ease) return;

        isSubmittingRating = true;
        ratingBtns.forEach(btn => btn.disabled = true);
        studyStatus.textContent = 'Saving review...';
        try {
            const query = new URLSearchParams({
                include_legacy: String(activeIncludeLegacy),
                acronym_only: String(activeAcronymOnly)
            });
            if (schedulingDebugEnabled) query.set('debug', '1');
            const response = await fetch(`${studyUrl(activeDeckId)}?${query}`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    front: currentCard.scheduleFront || currentCard.front,
                    ease
                })
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
            studiedCount++;
            showNextCard(data);
        } catch (err) {
            studyStatus.textContent = `Could not save review: ${err.message}`;
            ratingBtns.forEach(btn => btn.disabled = false);
        } finally {
            isSubmittingRating = false;
            ratingBtns.forEach(btn => btn.disabled = false);
        }
    }

    function updateStats() {
        remainingCountEl.textContent = studyCounts ? studyCounts.remaining : 0;
        studiedCountEl.textContent = studiedCount;
    }

    // Keyboard shortcuts: Space to flip, 1-4 to rate when flipped
    document.addEventListener('keydown', (e) => {
        if (document.activeElement.tagName === 'INPUT' || document.activeElement.tagName === 'SELECT') {
            return;
        }
        if (e.code === 'Space' && window.getSelection()?.toString()) {
            return;
        }
        if (!currentCard || cardWrapper.style.display === 'none') {
            return;
        }

        if (e.code === 'Space') {
            e.preventDefault();
            flipCard();
        } else if (flashcard.classList.contains('flipped')) {
            if (e.key === '1') handleRating('again');
            if (e.key === '2') handleRating('hard');
            if (e.key === '3') handleRating('good');
            if (e.key === '4') handleRating('easy');
        }
    });
})();
