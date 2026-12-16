// Global state for session protection
window.sessionState = {
    timerRunning: false,
    analysisInProgress: false
};

// Navigation logic for switching sections
window.showSection = function (sectionId, updateState = true) {
    console.log('Showing section:', sectionId);

    // If we are leaving the calculators section, reset all values.
    // (Checks what is on screen: after a plain <a href="#..."> link the
    // hash already names the new section.)
    const calcOpen = document.getElementById('calculatorsSection');
    if (calcOpen && calcOpen.style.display !== 'none' && sectionId !== 'calculators') {
        if (window.resetCalculators) window.resetCalculators();
    }

    // Check if we should warn the user before leaving
    if (sectionId === 'landing' && (window.sessionState.timerRunning || window.sessionState.analysisInProgress)) {
        const message = window.sessionState.analysisInProgress
            ? 'Your essay is currently being analyzed. Leaving now will interrupt the process. Are you sure?'
            : 'Your timer is running. Leaving now will end your session. Are you sure?';

        if (!confirm(message)) {
            return; // User cancelled, don't navigate
        }
    }

    const landingSection = document.getElementById('landingSection');
    const academicHubSection = document.getElementById('academicHubSection');
    const generalHubSection = document.getElementById('generalHubSection');
    const listeningSection = document.getElementById('listeningSection');
    const calculatorsSection = document.getElementById('calculatorsSection');
    const speakingHubSection = document.getElementById('speakingHubSection');
    const task2GeneratorSection = document.getElementById('task2GeneratorSection');
    const task1GeneratorSection = document.getElementById('task1GeneratorSection');


    // Hide all sections first
    if (landingSection) landingSection.style.display = 'none';
    if (academicHubSection) academicHubSection.style.display = 'none';
    if (generalHubSection) generalHubSection.style.display = 'none';
    if (calculatorsSection) calculatorsSection.style.display = 'none';
    if (speakingHubSection) speakingHubSection.style.display = 'none';
    if (task2GeneratorSection) task2GeneratorSection.style.display = 'none';
    if (task1GeneratorSection) task1GeneratorSection.style.display = 'none';
    if (listeningSection) listeningSection.style.display = 'none';
    const readingHubSection = document.getElementById('readingHubSection');
    if (readingHubSection) readingHubSection.style.display = 'none';


    // Show requested section
    if (sectionId === 'landing' || sectionId === '') {
        if (landingSection) landingSection.style.display = 'block';
        if (updateState) {
            try {
                history.pushState({ section: 'landing' }, '', window.location.pathname);
            } catch (e) {
                console.warn('History pushState failed:', e);
            }
        }
    } else if (sectionId === 'academic_hub') {
        if (academicHubSection) {
            academicHubSection.style.display = 'block';
            window.scrollTo({ top: 0, behavior: 'smooth' });
        }
        if (updateState) {
            try {
                history.pushState({ section: 'academic_hub' }, '', '#academic-hub');
            } catch (e) {
                console.warn('History pushState failed:', e);
                window.location.hash = 'academic-hub';
            }
        }
    } else if (sectionId === 'general_hub') {
        if (generalHubSection) {
            generalHubSection.style.display = 'block';
            window.scrollTo({ top: 0, behavior: 'smooth' });
        }
        if (updateState) {
            try {
                history.pushState({ section: 'general_hub' }, '', '#general-hub');
            } catch (e) {
                console.warn('History pushState failed:', e);
                window.location.hash = 'general-hub';
            }
        }
    } else if (sectionId === 'task2') {
        // Writing has its own pages (templates/tests/writing.html)
        window.location.href = '/test/writing/task2';
    } else if (sectionId === 'calculators') {
        if (calculatorsSection) {
            calculatorsSection.style.display = 'block';
            window.scrollTo({ top: 0, behavior: 'smooth' });
        }
        if (updateState) {
            try {
                history.pushState({ section: 'calculators' }, '', '#calculators');
            } catch (e) {
                console.warn('History pushState failed:', e);
                window.location.hash = 'calculators';
            }
        }
    } else if (sectionId === 'task1_academic' || sectionId === 'task1_general') {
        window.location.href = sectionId === 'task1_general'
            ? '/test/writing/task1/general' : '/test/writing/task1/academic';
    } else if (sectionId === 'speaking_hub') {
        if (speakingHubSection) {
            speakingHubSection.style.display = 'block';
            window.scrollTo({ top: 0, behavior: 'smooth' });
        }
        if (updateState) {
            try {
                history.pushState({ section: 'speaking_hub' }, '', '#speaking-hub');
            } catch (e) {
                console.warn('History pushState failed:', e);
                window.location.hash = 'speaking-hub';
            }
        }
    } else if (sectionId.startsWith('speaking_part')) {
        // Speaking parts have their own pages (templates/tests/speaking.html)
        window.location.href = `/test/speaking/part${sectionId.split('_part')[1] || 1}`;
    } else if (sectionId === 'task1_academic_generator' || sectionId === 'task1_general_generator') {
        const task1GeneratorSection = document.getElementById('task1GeneratorSection');
        if (task1GeneratorSection) {
            const isAcademic = sectionId === 'task1_academic_generator';
            const header = document.getElementById('task1GenHeader');
            const subheader = document.getElementById('task1GenSubheader');
            const uploadWrapper = document.getElementById('gen1-upload-wrapper');
            const typeInput = document.getElementById('task1GenType');
            const topicInput = document.getElementById('gen1-topic');

            header.textContent = isAcademic ? 'Academic Task 1 Generator' : 'General Task 1 Generator';
            subheader.textContent = isAcademic
                ? 'Generate high-scoring Band 9 Reports instantly'
                : 'Generate high-scoring Band 9 Letters instantly';

            if (uploadWrapper) {
                uploadWrapper.style.display = isAcademic ? 'flex' : 'none';
            }
            if (typeInput) {
                typeInput.value = isAcademic ? 'academic' : 'general';
            }
            if (topicInput) {
                topicInput.placeholder = isAcademic
                    ? 'Enter the IELTS Academic Writing Task 1 topic here...'
                    : 'Enter the IELTS General Writing Task 1 situation/topic here...';
            }

            task1GeneratorSection.style.display = 'block';
            window.scrollTo({ top: 0, behavior: 'smooth' });
        }
        if (updateState) {
            try {
                history.pushState({ section: sectionId }, '', '#' + sectionId);
            } catch (e) {
                console.warn('History pushState failed:', e);
                window.location.hash = sectionId;
            }
        }
    } else if (sectionId === 'listening') {
        // ── Listening Tests Hub ───────────────────────────────────────
        const lSection = document.getElementById('listeningSection');
        if (lSection) {
            lSection.style.display = 'block';
            window.scrollTo({ top: 0, behavior: 'smooth' });
            // Load tests list (static/js/test_lists.js)
            if (window.smTestLists) window.smTestLists.load('listening');
        }
        if (updateState) {
            try {
                history.pushState({ section: sectionId }, '', '#listening');
            } catch (e) {
                console.warn('History pushState failed:', e);
                window.location.hash = 'listening';
            }
        }
    } else if (sectionId === 'listening_test') {
        // The Listening test has its own page (templates/tests/listening.html)
        const slug = arguments[2] || null;
        if (slug) window.location.href = `/test/listening/${encodeURIComponent(slug)}`;

    } else if (sectionId === 'task2_generator') {
        const task2GeneratorSection = document.getElementById('task2GeneratorSection');
        if (task2GeneratorSection) {
            task2GeneratorSection.style.display = 'block';
            window.scrollTo({ top: 0, behavior: 'smooth' });
        }
        if (updateState) {
            try {
                history.pushState({ section: sectionId }, '', '#' + sectionId);
            } catch (e) {
                console.warn('History pushState failed:', e);
                window.location.hash = sectionId;
            }
        }
    } else if (sectionId === 'reading_hub') {
        // ── Reading Tests Hub (student listing) ───────────────
        const rhSection = document.getElementById('readingHubSection');
        if (rhSection) {
            rhSection.style.display = 'block';
            window.scrollTo({ top: 0, behavior: 'smooth' });
        }
        if (updateState) {
            try {
                history.pushState({ section: 'reading_hub' }, '', '#reading_hub');
            } catch (e) {
                window.location.hash = 'reading_hub';
            }
        }
        loadReadingTests();

    } else if (sectionId === 'reading_test') {
        // The Reading test has its own page (templates/tests/reading.html)
        const slug = arguments[2] || null;
        if (slug) window.location.href = `/test/reading/${encodeURIComponent(slug)}`;
    }

}

// Handle browser Back/Forward navigation
// Entries made by showSection() carry a state. Entries made by plain
// <a href="#..."> links have none: the hashchange handler routes those, so
// skip them here. Routing them twice loaded test lists twice (duplicate
// cards) and briefly showed the landing page, which could trigger the
// "timer is running" prompt.
window.addEventListener('popstate', (event) => {
    if (!event.state || !event.state.section) return;
    const section = event.state.section;

    // Always attempt to reset calculators when navigating via browser history
    if (window.resetCalculators) {
        window.resetCalculators();
    }

    showSection(section, false);
});

// Check URL on initial load and handle hashes
function handleHashRoute(hash) {
    if (!hash) {
        showSection('landing', false);
        return;
    }
    
    if (hash.startsWith('reading-test/')) {
        // Old link: the Reading test now has its own page
        const slug = hash.split('/')[1];
        if (slug) {
            window.location.replace(`/test/reading/${encodeURIComponent(slug)}`);
            return;
        }
        showSection('reading_hub', false);
    } else if (hash.startsWith('listening-test/')) {
        // Old link: the Listening test now has its own page
        const slug = hash.split('/')[1];
        if (slug) {
            window.location.replace(`/test/listening/${encodeURIComponent(slug)}`);
            return;
        }
        showSection('listening', false);
    } else if (hash === 'task2') {
        // Old link: Writing has its own pages
        window.location.replace('/test/writing/task2');
        return;
    } else if (hash === 'calculators') {
        showSection('calculators', false);
    } else if (hash === 'task1_academic' || hash === 'task1_general') {
        window.location.replace(hash === 'task1_general' ? '/test/writing/task1/general' : '/test/writing/task1/academic');
        return;
    } else if (/^speaking_part[123]$/.test(hash)) {
        // Old link: Speaking parts have their own pages
        window.location.replace(`/test/speaking/part${hash.slice(-1)}`);
        return;
    } else if (hash === 'task2_generator') {
        showSection('task2_generator', false);
    } else if (hash === 'task1_academic_generator') {
        showSection('task1_academic_generator', false);
    } else if (hash === 'task1_general_generator') {
        showSection('task1_general_generator', false);
    } else if (hash === 'listening') {
        showSection('listening', false);
    } else if (hash === 'reading_hub') {
        showSection('reading_hub', false);
    } else if (hash === 'academic-hub') {
        showSection('academic_hub', false);
    } else if (hash === 'general-hub') {
        showSection('general_hub', false);
    } else if (hash === 'speaking-hub') {
        showSection('speaking_hub', false);
    } else if (hash === 'landing') {
        showSection('landing', false);
    } else {
        showSection('landing', false);
    }
}

window.addEventListener('load', () => {
    const hash = window.location.hash.replace('#', '');
    handleHashRoute(hash);
});

window.addEventListener('hashchange', () => {
    const hash = window.location.hash.replace('#', '');
    handleHashRoute(hash);
});




document.addEventListener('DOMContentLoaded', () => {
    // Theme Toggle Logic
    const themeToggle = document.getElementById('themeToggle');
    const sunIcon = document.getElementById('sunIcon');
    const moonIcon = document.getElementById('moonIcon');
    const htmlElement = document.documentElement;

    // Check for saved theme preference or default to light mode
    const currentTheme = localStorage.getItem('sm-theme') || 'light';
    htmlElement.setAttribute('data-theme', currentTheme);

    if (themeToggle) {
        themeToggle.addEventListener('click', () => {
            const currentTheme = htmlElement.getAttribute('data-theme');
            const newTheme = currentTheme === 'light' ? 'dark' : 'light';

            htmlElement.setAttribute('data-theme', newTheme);
            localStorage.setItem('sm-theme', newTheme);
        });
    }

    // Browser beforeunload protection
    window.addEventListener('beforeunload', (e) => {
        if (window.sessionState.timerRunning || window.sessionState.analysisInProgress) {
            e.preventDefault();
            e.returnValue = ''; // Required for Chrome
            return ''; // Required for some browsers
        }
    });

    // Writing Task 1 and Task 2 have their own pages (templates/tests/writing.html)

    // --- Calculator Logic ---

    // Constraints & Validation
    function clamp(val, min, max) {
        return Math.max(min, Math.min(max, val));
    }

    // Tab Switching
    const calcTabs = document.querySelectorAll('.calc-tab');
    const calcContents = document.querySelectorAll('.calc-content');

    calcTabs.forEach(tab => {
        tab.addEventListener('click', () => {
            const target = tab.dataset.tab;
            calcTabs.forEach(t => t.classList.remove('active'));
            calcContents.forEach(c => c.style.display = 'none');

            tab.classList.add('active');
            document.getElementById(`calc-${target}`).style.display = 'block';
        });
    });

    // Overall Band Score Calculation
    const overallInputs = ['listening', 'reading', 'writing', 'speaking'];
    overallInputs.forEach(id => {
        const input = document.getElementById(`overall-${id}`);
        input.addEventListener('change', (e) => {
            // Enforce 0-9 range and 0.5 increments on change
            let val = parseFloat(e.target.value) || 0;
            val = clamp(Math.round(val * 2) / 2, 0, 9);
            e.target.value = val.toFixed(1);
            updateOverallScore();
        });
        input.addEventListener('input', updateOverallScore);
    });

    function updateOverallScore() {
        const scores = overallInputs.map(id => {
            let val = parseFloat(document.getElementById(`overall-${id}`).value) || 0;
            return clamp(val, 0, 9);
        });
        const mean = scores.reduce((a, b) => a + b, 0) / 4;

        // Official IELTS Rounding:
        // Average 6.25 -> 6.5, 6.75 -> 7.0
        // This is equivalent to rounding to the nearest 0.5
        const rounded = Math.round(mean * 2) / 2;
        document.getElementById('overall-result').textContent = rounded.toFixed(1);
    }

    // Speaking Parts 1-3 have their own pages (templates/tests/speaking.html)

    // --- Essay Generator Logic ---
    const generatorForm = document.getElementById('generatorForm');
    const genTopic = document.getElementById('gen-topic');
    const genIdeas = document.getElementById('gen-ideas');

    // const genParagraphs = document.getElementById('gen-paragraphs'); // Removed select
    const genSubmitBtn = document.getElementById('genSubmitBtn');
    const genLoading = document.getElementById('gen-loading');
    const genResultArea = document.getElementById('gen-resultArea');
    const generatedEssayContent = document.getElementById('generatedEssayContent');
    const copyEssayBtn = document.getElementById('copyEssayBtn');

    if (generatorForm) {
        generatorForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            const topic = genTopic.value.trim();
            const ideas = genIdeas.value.trim();

            // Get value from checked radio button
            const selectedRadio = document.querySelector('input[name="num_paragraphs"]:checked');
            const num_paragraphs = selectedRadio ? selectedRadio.value : 3;

            if (!topic) {
                alert('Please provide a topic.');
                return;
            }

            genSubmitBtn.disabled = true;
            genLoading.style.display = 'flex';
            genResultArea.classList.remove('show');
            window.sessionState.analysisInProgress = true;

            try {
                const response = await fetch('/api/writing/task2/generate', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ topic, ideas, num_paragraphs })
                });

                const data = await response.json();

                if (data.success) {
                    generatedEssayContent.textContent = data.essay;
                    genResultArea.classList.add('show');
                    // Scroll to results
                    setTimeout(() => {
                        genResultArea.scrollIntoView({ behavior: 'smooth', block: 'start' });
                    }, 100);
                } else {
                    alert(data.error || 'Something went wrong.');
                }
            } catch (err) {
                alert('Network error. Please check your connection.');
            } finally {
                genSubmitBtn.disabled = false;
                genLoading.style.display = 'none';
                window.sessionState.analysisInProgress = false;
            }
        });
    }

    if (copyEssayBtn) {
        copyEssayBtn.addEventListener('click', () => {
            const text = generatedEssayContent.textContent;
            navigator.clipboard.writeText(text).then(() => {
                const originalText = copyEssayBtn.innerHTML;
                copyEssayBtn.innerHTML = '<i data-lucide="check"></i> Copied!';
                if (window.lucide) lucide.createIcons();
                setTimeout(() => {
                    copyEssayBtn.innerHTML = originalText;
                    if (window.lucide) lucide.createIcons();
                }, 2000);
            });
        });
    }


    // Listening Score Calculation
    const listeningRawInput = document.getElementById('listening-raw');
    if (listeningRawInput) listeningRawInput.addEventListener('input', (e) => {
        let raw = parseInt(e.target.value) || 0;
        if (raw > 40) e.target.value = 40;
        if (raw < 0) e.target.value = 0;
        raw = clamp(raw, 0, 40);
        document.getElementById('listening-band').textContent = mapRawToBand(raw, 'listening').toFixed(1);
    });

    // Reading Score Calculation
    const readingType = document.getElementById('reading-type');
    const readingRaw = document.getElementById('reading-raw');

    [readingType, readingRaw].forEach(el => {
        el.addEventListener('input', () => {
            let raw = parseInt(readingRaw.value) || 0;
            if (raw > 40) readingRaw.value = 40;
            if (raw < 0) readingRaw.value = 0;
            raw = clamp(raw, 0, 40);
            const type = readingType.value;
            document.getElementById('reading-band').textContent = mapRawToBand(raw, 'reading', type).toFixed(1);
        });
    });

    function mapRawToBand(raw, module, type = 'academic') {
        if (raw <= 0) return 0.0;

        if (module === 'listening') {
            if (raw >= 39) return 9.0;
            if (raw >= 37) return 8.5;
            if (raw >= 35) return 8.0;
            if (raw >= 32) return 7.5;
            if (raw >= 30) return 7.0;
            if (raw >= 26) return 6.5;
            if (raw >= 23) return 6.0;
            if (raw >= 18) return 5.5;
            if (raw >= 16) return 5.0;
            if (raw >= 13) return 4.5;
            if (raw >= 10) return 4.0;
            if (raw >= 6) return 3.5;
            if (raw >= 4) return 3.0;
            return 2.5;
        } else if (module === 'reading' && type === 'academic') {
            if (raw >= 39) return 9.0;
            if (raw >= 37) return 8.5;
            if (raw >= 35) return 8.0;
            if (raw >= 33) return 7.5;
            if (raw >= 30) return 7.0;
            if (raw >= 27) return 6.5;
            if (raw >= 23) return 6.0;
            if (raw >= 19) return 5.5;
            if (raw >= 15) return 5.0;
            if (raw >= 13) return 4.5;
            if (raw >= 10) return 4.0;
            if (raw >= 7) return 3.5;
            if (raw >= 5) return 3.0;
            return 2.5;
        } else if (module === 'reading' && type === 'general') {
            if (raw >= 40) return 9.0;
            if (raw >= 39) return 8.5;
            if (raw >= 37) return 8.0;
            if (raw >= 36) return 7.5;
            if (raw >= 34) return 7.0;
            if (raw >= 32) return 6.5;
            if (raw >= 30) return 6.0;
            if (raw >= 27) return 5.5;
            if (raw >= 23) return 5.0;
            if (raw >= 19) return 4.5;
            if (raw >= 15) return 4.0;
            if (raw >= 12) return 3.5;
            if (raw >= 9) return 3.0;
            return 2.5;
        }
        return 0.0;
    }

    // Expose reset function globally
    window.resetCalculators = function () {
        console.log('Resetting all calculators...');

        // Reset Overall Inputs
        overallInputs.forEach(id => {
            const input = document.getElementById(`overall-${id}`);
            if (input) input.value = "0.0";
        });
        const overallResult = document.getElementById('overall-result');
        if (overallResult) overallResult.textContent = "0.0";

        // Reset Listening
        const listeningRaw = document.getElementById('listening-raw');
        if (listeningRaw) listeningRaw.value = "0";
        const listeningBand = document.getElementById('listening-band');
        if (listeningBand) listeningBand.textContent = "0.0";

        // Reset Reading
        const readingRawInput = document.getElementById('reading-raw');
        if (readingRawInput) readingRawInput.value = "0";
        const readingBand = document.getElementById('reading-band');
        if (readingBand) readingBand.textContent = "0.0";
    };
});

// --- Task 1 Generator Logic (Academic & General) ---
const t1GenForm = document.getElementById('task1GenForm');
const t1GenTopic = document.getElementById('gen1-topic');
const t1GenType = document.getElementById('task1GenType');
const t1GenImageInput = document.getElementById('gen1-image');
const t1GenSubmitBtn = document.getElementById('gen1SubmitBtn');
const t1GenLoading = document.getElementById('gen1-loading');
const t1GenResultArea = document.getElementById('gen1-resultArea');
const t1GeneratedContent = document.getElementById('generatedTask1Content');
const t1CopyBtn = document.getElementById('copyTask1Btn');
const t1GenFileNameSpan = document.getElementById('gen1-fileName');
const t1GenImagePreview = document.getElementById('gen1-imagePreview');
const t1GenPreviewImg = t1GenImagePreview ? t1GenImagePreview.querySelector('img') : null;
const t1GenRemoveImg = document.getElementById('gen1-removeImg');
const t1GenUploadPlaceholder = document.getElementById('gen1-uploadPlaceholder');

// Image Handling for Generator
if (t1GenImageInput) {
    t1GenImageInput.addEventListener('change', (e) => {
        const file = e.target.files[0];
        if (file) {
            t1GenFileNameSpan.textContent = file.name;
            const reader = new FileReader();
            reader.onload = (re) => {
                t1GenPreviewImg.src = re.target.result;
                t1GenUploadPlaceholder.style.display = 'none';
                t1GenImagePreview.style.display = 'block';
            };
            reader.readAsDataURL(file);
        }
    });
}

if (t1GenRemoveImg) {
    t1GenRemoveImg.addEventListener('click', (e) => {
        e.stopPropagation();
        t1GenImageInput.value = '';
        t1GenFileNameSpan.textContent = 'No file chosen';
        t1GenPreviewImg.src = '';
        t1GenUploadPlaceholder.style.display = 'flex';
        t1GenImagePreview.style.display = 'none';
    });
}

if (t1GenForm) {
    t1GenForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const topic = t1GenTopic.value.trim();
        const type = t1GenType.value;
        const imageFile = t1GenImageInput.files[0];

        if (!topic) {
            alert('Please provide a topic/question.');
            return;
        }

        t1GenSubmitBtn.disabled = true;
        t1GenLoading.style.display = 'flex';
        t1GenResultArea.classList.remove('show');
        window.sessionState.analysisInProgress = true;

        try {
            const endpoint = type === 'academic'
                ? '/api/writing/task1/generate/academic'
                : '/api/writing/task1/generate/general';

            let response;

            if (type === 'academic') {
                // Use FormData for file upload
                const formData = new FormData();
                formData.append('topic', topic);
                if (imageFile) {
                    formData.append('chart_image', imageFile);
                }
                response = await fetch(endpoint, {
                    method: 'POST',
                    body: formData
                });
            } else {
                // Use JSON for General
                response = await fetch(endpoint, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ topic })
                });
            }

            const data = await response.json();

            if (data.success) {
                const content = type === 'academic' ? data.report : data.letter;
                t1GeneratedContent.textContent = content;
                t1GenResultArea.classList.add('show');
                setTimeout(() => {
                    t1GenResultArea.scrollIntoView({ behavior: 'smooth', block: 'start' });
                }, 100);
            } else {
                alert(data.error || 'Something went wrong.');
            }
        } catch (err) {
            alert('Network error. Please check your connection.');
        } finally {
            t1GenSubmitBtn.disabled = false;
            t1GenLoading.style.display = 'none';
            window.sessionState.analysisInProgress = false;
        }
    });
}

if (t1CopyBtn) {
    t1CopyBtn.addEventListener('click', () => {
        const text = t1GeneratedContent.textContent;
        navigator.clipboard.writeText(text).then(() => {
            const originalText = t1CopyBtn.innerHTML;
            t1CopyBtn.innerHTML = '<i data-lucide="check"></i> Copied!';
            if (window.lucide) lucide.createIcons();
            setTimeout(() => {
                t1CopyBtn.innerHTML = originalText;
                if (window.lucide) lucide.createIcons();
            }, 2000);
        });
    });
}
// Handle browser back/forward buttons
// (A second, window.onpopstate router used to live here. It duplicated the
// popstate and hashchange handlers above, so every Back/Forward and every
// hash link ran showSection() twice. Removed.)

// Reading Hub: the list is drawn by static/js/test_lists.js
function loadReadingTests() {
    if (window.smTestLists) window.smTestLists.load('reading');
}
