export async function getExplanation(card, settings, force = false) {
    const front = card.schedule_front || card.front;
    const note = card.note || '';
    const prompt = settings.prompt.replaceAll(settings.promptToken, front)
        + (note ? `\n\nAdditional card note: ${note}` : '');
    const grounding = settings.grounding && !settings.model.startsWith('gemma-');

    if (!force) {
        const cached = await fetch(settings.cardUrl, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                front,
                prompt,
                model: settings.model,
                grounding
            })
        });
        const cachedData = await cached.json();
        if (!cached.ok) {
            throw new Error(cachedData.error || `Card lookup failed (HTTP ${cached.status})`);
        }
        if (cachedData.found) {
            return {
                text: cachedData.back,
                sources: cachedData.sources || [],
                cached: true
            };
        }
    }

    let apiKey;
    try {
        apiKey = localStorage.getItem('gemini_api_key')?.trim();
    } catch (error) {
        throw new Error(`Could not read the API key from browser storage: ${error.message}`);
    }
    if (!apiKey) {
        const error = new Error('Add your Google AI Studio API key in Settings to generate an explanation.');
        error.code = 'missing-api-key';
        throw error;
    }

    const payload = {
        contents: [{ parts: [{ text: prompt }] }]
    };
    if (settings.model.startsWith('gemma-4')) {
        payload.generationConfig = {
            thinkingConfig: { thinkingLevel: 'minimal' }
        };
    }
    if (grounding) {
        payload.tools = [{ google_search: {} }];
    }

    const response = await fetch(
        `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(settings.model)}:generateContent`,
        {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'x-goog-api-key': apiKey
            },
            body: JSON.stringify(payload)
        }
    );
    const data = await response.json();
    if (!response.ok) {
        throw new Error(data?.error?.message || `AI request failed (HTTP ${response.status})`);
    }

    const candidate = data.candidates?.[0];
    const parts = candidate?.content?.parts || [];
    const text = parts
        .filter(part => !part.thought && typeof part.text === 'string')
        .map(part => part.text)
        .join('\n')
        .trim();
    if (!text) {
        throw new Error('The AI response did not contain an explanation.');
    }
    const chunks = candidate?.groundingMetadata?.groundingChunks || [];
    const sources = chunks
        .filter(chunk => chunk.web?.uri)
        .map(chunk => ({
            title: chunk.web.title || chunk.web.uri,
            uri: chunk.web.uri
        }));

    let saveError = null;
    try {
        const saved = await fetch(settings.cardUrl, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                front,
                prompt,
                model: settings.model,
                grounding,
                back: text,
                sources
            })
        });
        const savedData = await saved.json();
        if (!saved.ok) {
            throw new Error(savedData.error || `Card save failed (HTTP ${saved.status})`);
        }
    } catch (error) {
        saveError = error.message;
    }

    return { text, sources, cached: false, saveError };
}

export function renderExplanation(output, sourcesElement, result) {
    output.replaceChildren();
    sourcesElement.replaceChildren();

    let list = null;
    for (const line of result.text.split(/\r?\n/)) {
        const bullet = line.match(/^\s*[-*]\s+(.+)$/);
        if (bullet) {
            if (!list) {
                list = document.createElement('ul');
                output.append(list);
            }
            const item = document.createElement('li');
            appendInline(item, bullet[1]);
            list.append(item);
            continue;
        }
        list = null;
        if (!line.trim()) continue;
        const paragraph = document.createElement('p');
        appendInline(paragraph, line);
        output.append(paragraph);
    }

    const safeSources = (result.sources || []).filter(source => {
        try {
            const url = new URL(source.uri);
            return url.protocol === 'https:' || url.protocol === 'http:';
        } catch {
            return false;
        }
    });
    if (safeSources.length) {
        const heading = document.createElement('strong');
        heading.textContent = 'Sources';
        sourcesElement.append(heading);
        for (const source of safeSources) {
            const link = document.createElement('a');
            link.href = source.uri;
            link.target = '_blank';
            link.rel = 'noopener noreferrer';
            link.textContent = `${source.title || source.uri} ↗`;
            sourcesElement.append(link);
        }
    }
}

function appendInline(parent, text) {
    const formatting = /(\*\*(.+?)\*\*|`([^`]+)`|\*([^*]+)\*)/g;
    let lastIndex = 0;
    for (const match of text.matchAll(formatting)) {
        const index = match.index;
        if (index > lastIndex) {
            parent.append(document.createTextNode(text.slice(lastIndex, index)));
        }
        const element = document.createElement(match[2] ? 'strong' : match[3] ? 'code' : 'em');
        element.textContent = match[2] || match[3] || match[4];
        parent.append(element);
        lastIndex = index + match[0].length;
    }
    if (lastIndex < text.length) {
        parent.append(document.createTextNode(text.slice(lastIndex)));
    }
}
