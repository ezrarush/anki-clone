const settingsForm = document.getElementById('settings-form');
const apiKeyInput = document.getElementById('api-key');
const settingsStatus = document.getElementById('settings-status');
const storageWarning = document.getElementById('storage-warning');

try {
    apiKeyInput.value = localStorage.getItem('gemini_api_key') || '';
} catch (error) {
    apiKeyInput.disabled = true;
    apiKeyInput.placeholder = 'Browser storage is unavailable';
    settingsStatus.textContent = `The API key could not be loaded: ${error.message}`;
}

settingsForm.addEventListener('submit', () => {
    try {
        localStorage.setItem('gemini_api_key', apiKeyInput.value.trim());
        localStorage.setItem('gemini_model', settingsForm.elements.model.value);
        localStorage.setItem(
            'gemini_grounding',
            String(settingsForm.elements.grounding.checked)
        );
        localStorage.setItem(
            'anki_debug_mode',
            String(settingsForm.elements.debug.checked)
        );
    } catch (error) {
        storageWarning.value = 'true';
        settingsStatus.textContent =
            `Browser settings could not be saved: ${error.message}`;
    }
});
