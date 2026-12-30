import { getExplanation, renderExplanation } from './explanations.js';

const cardElement = document.getElementById('browse-card');
const flashcard = document.getElementById('flashcard');
const showAnswerButton = document.getElementById('show-answer');
const flipBackButton = document.getElementById('flip-back');
const statusElement = document.getElementById('explanation-status');
const output = document.getElementById('explanation-output');
const sources = document.getElementById('sources-output');
const rerunButton = document.getElementById('rerun-answer');
const retrieveButton = document.getElementById('retrieve-missing');
const bulkStatus = document.getElementById('bulk-status');
const card = JSON.parse(document.getElementById('selected-card-data').textContent);
const settings = {
    prompt: cardElement.dataset.prompt,
    promptToken: cardElement.dataset.promptToken,
    model: cardElement.dataset.model,
    grounding: cardElement.dataset.grounding === 'true',
    cardUrl: cardElement.dataset.cardUrl,
    settingsUrl: cardElement.dataset.settingsUrl
};
let requestPending = false;
let explanationLoaded = false;
let isFlipped = false;

if (card.has_back) {
    renderExplanation(output, sources, {
        text: card.back,
        sources: card.sources || []
    });
    statusElement.textContent = 'Loaded saved explanation.';
    explanationLoaded = true;
}

flashcard.addEventListener('click', event => {
    if (event.target.closest('button, a')) return;
    if (window.getSelection()?.toString()) return;
    setFlipped(!isFlipped);
});
showAnswerButton.addEventListener('click', () => setFlipped(true));
flipBackButton.addEventListener('click', () => setFlipped(false));
rerunButton.addEventListener('click', () => loadExplanation(true));
retrieveButton.addEventListener('click', retrieveMissing);
document.addEventListener('keydown', event => {
    if (document.activeElement.matches('input, select, textarea, button, a')) return;
    if (window.getSelection()?.toString()) return;
    if (event.code === 'Space') {
        event.preventDefault();
        setFlipped(!isFlipped);
    }
});

function setFlipped(flipped) {
    isFlipped = flipped;
    flashcard.classList.toggle('flipped', isFlipped);
    if (isFlipped && !explanationLoaded) loadExplanation();
}

async function loadExplanation(force = false, selectedCard = card) {
    if (requestPending) return null;
    const isCurrentCard = selectedCard.front === card.front;
    requestPending = true;
    if (isCurrentCard) {
        rerunButton.disabled = true;
        statusElement.textContent = force ? 'Generating a new explanation...' : 'Loading explanation...';
    }
    try {
        const result = await getExplanation(selectedCard, settings, force);
        if (isCurrentCard) {
            renderExplanation(output, sources, result);
            card.has_back = !result.saveError;
            card.back = result.text;
            card.sources = result.sources || [];
            statusElement.textContent = result.saveError
                ? `Explanation generated, but it could not be saved: ${result.saveError}`
                : result.cached
                    ? 'Loaded saved explanation.'
                    : `Generated with ${settings.model}.`;
            explanationLoaded = true;
        }
        if (result && !result.saveError) {
            const entry = [...document.querySelectorAll('.browse-card-link')]
                .find(item => item.dataset.front === selectedCard.front);
            if (entry) markBackSaved(entry);
        }
        return result;
    } catch (error) {
        if (isCurrentCard) showError(error);
        return { failed: true, error };
    } finally {
        requestPending = false;
        if (isCurrentCard) rerunButton.disabled = false;
    }
}

async function retrieveMissing() {
    const entries = [...document.querySelectorAll('.browse-card-link[data-has-back="false"]')];
    if (!entries.length) {
        bulkStatus.textContent = 'All cards already have matching saved backs.';
        return;
    }

    retrieveButton.disabled = true;
    let retrieved = 0;
    let cached = 0;
    let failed = 0;
    let missingApiKey = false;
    let lastError = '';
    try {
        for (const [index, entry] of entries.entries()) {
            bulkStatus.textContent = `Checking card ${index + 1} of ${entries.length}...`;
            const result = await loadExplanation(false, {
                front: entry.dataset.front,
                note: entry.dataset.note
            });
            if (result?.failed) {
                failed++;
                lastError = result.error.message;
                if (result.error.code === 'missing-api-key') {
                    missingApiKey = true;
                    break;
                }
            } else if (result?.cached) {
                cached++;
            } else if (result?.saveError) {
                failed++;
                lastError = result.saveError;
            } else if (result) {
                retrieved++;
            }
            if (result && !result.failed && !result.saveError) markBackSaved(entry);
        }
        bulkStatus.textContent =
            `Finished: ${retrieved} retrieved, ${cached} already cached, ${failed} failed.` +
            (missingApiKey ? ' Add your API key in Settings to retrieve uncached backs.' : '') +
            (lastError && !missingApiKey ? ` Last error: ${lastError}` : '');
    } catch (error) {
        bulkStatus.textContent = `Could not retrieve missing backs: ${error.message}`;
    } finally {
        retrieveButton.disabled = false;
    }
}

function markBackSaved(entry) {
    entry.dataset.hasBack = 'true';
    entry.classList.remove('is-missing-back');
    entry.querySelector('.browse-card-status').textContent = 'Back saved';
    const allSaved = !document.querySelector('.browse-card-link[data-has-back="false"]');
    retrieveButton.disabled = allSaved;
}

function showError(error) {
    statusElement.replaceChildren(document.createTextNode(`${error.message} `));
    if (error.code === 'missing-api-key') {
        const link = document.createElement('a');
        link.href = settings.settingsUrl;
        link.textContent = 'Open Settings';
        statusElement.append(link);
    }
}
