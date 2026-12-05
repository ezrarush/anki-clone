(() => {
        const apiKeyInput = document.getElementById('apiKeyInput');
        const modelSelect = document.getElementById('modelSelect');
        const groundingToggle = document.getElementById('groundingToggle');
        const scheduleDebugToggle = document.getElementById('scheduleDebugToggle');
        const saveStatus = document.getElementById('saveStatus');
        const saveSettingsBtn = document.getElementById('saveSettingsBtn');

        const savedKey = localStorage.getItem('gemini_api_key');
        const savedModel = localStorage.getItem('gemini_model');
        const savedGrounding = localStorage.getItem('gemini_grounding');
        const savedScheduleDebug = localStorage.getItem('anki_debug_mode');

        if (savedKey) apiKeyInput.value = savedKey;
        if (savedModel && Array.from(modelSelect.options).some(option => option.value === savedModel)) {
            modelSelect.value = savedModel;
        }
        groundingToggle.checked = savedGrounding === 'true';
        scheduleDebugToggle.checked = savedScheduleDebug === 'true';

        saveSettingsBtn.addEventListener('click', () => {
            localStorage.setItem('gemini_api_key', apiKeyInput.value.trim());
            localStorage.setItem('gemini_model', modelSelect.value);
            localStorage.setItem('gemini_grounding', groundingToggle.checked);
            localStorage.setItem('anki_debug_mode', scheduleDebugToggle.checked);
            saveStatus.textContent = `Saved. Active model: ${modelSelect.value}`;
        });
})();
    