import { getExplanation, renderExplanation } from './explanations.js';

const cardElement = document.getElementById('study-card');
const flashcard = document.getElementById('flashcard');
const showAnswerButton = document.getElementById('show-answer');
const flipBackButton = document.getElementById('flip-back');
const ratingForm = document.getElementById('rating-form');
const statusElement = document.getElementById('explanation-status');
const output = document.getElementById('explanation-output');
const sources = document.getElementById('sources-output');
const rerunButton = document.getElementById('rerun-answer');
let explanationLoaded = false;
let requestPending = false;
let isFlipped = false;

const card = {
    front: cardElement.dataset.front,
    note: cardElement.dataset.note
};
const settings = {
    prompt: cardElement.dataset.prompt,
    promptToken: cardElement.dataset.promptToken,
    model: cardElement.dataset.model,
    grounding: cardElement.dataset.grounding === 'true',
    cardUrl: cardElement.dataset.cardUrl,
    settingsUrl: cardElement.dataset.settingsUrl
};

flashcard.addEventListener('click', event => {
    if (event.target.closest('button, a, form')) return;
    if (window.getSelection()?.toString()) return;
    setFlipped(!isFlipped);
});
showAnswerButton.addEventListener('click', () => setFlipped(true));
flipBackButton.addEventListener('click', () => setFlipped(false));
rerunButton.addEventListener('click', () => loadExplanation(true));

function setFlipped(flipped) {
    isFlipped = flipped;
    flashcard.classList.toggle('flipped', isFlipped);
    ratingForm.hidden = !isFlipped;
    if (isFlipped && !explanationLoaded) loadExplanation();
}

async function loadExplanation(force = false) {
    if (requestPending) return;
    requestPending = true;
    rerunButton.disabled = true;
    statusElement.textContent = force ? 'Generating a new explanation...' : 'Loading explanation...';
    try {
        const result = await getExplanation(card, settings, force);
        renderExplanation(output, sources, result);
        explanationLoaded = true;
        statusElement.textContent = result.saveError
            ? `Explanation generated, but it could not be saved: ${result.saveError}`
            : result.cached
                ? 'Loaded saved explanation.'
                : `Generated with ${settings.model}.`;
    } catch (error) {
        showError(error);
    } finally {
        requestPending = false;
        rerunButton.disabled = false;
    }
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

document.addEventListener('keydown', event => {
    if (document.activeElement.matches('input, select, textarea, button, a')) return;
    if (window.getSelection()?.toString()) return;
    if (event.code === 'Space') {
        event.preventDefault();
        setFlipped(!isFlipped);
        return;
    }
    const ease = { '1': 1, '2': 2, '3': 3, '4': 4 }[event.key];
    if (!ease || !isFlipped) return;
    event.preventDefault();
    ratingForm.querySelector(`[name="ease"][value="${ease}"]`).click();
});
