/* ═══════════════════════════════════════════════════════════
   generators.js — Writing model answer generators
     /tools/writing-task-2-essay-generator   (templates/pages/essay_generator.html)
     /tools/writing-task-1-report-generator  (templates/pages/task1_generator.html)
     /tools/writing-task-1-letter-generator  (same page, General Training)
   Errors come from the API as plain messages (utils/api_errors.py).
   ═══════════════════════════════════════════════════════════ */
// Set while a model answer is being written: leaving asks first
window.sessionState = { analysisInProgress: false };

window.addEventListener('beforeunload', (e) => {
    if (window.sessionState.analysisInProgress) {
        e.preventDefault();
        e.returnValue = ''; // Required for Chrome
        return ''; // Required for some browsers
    }
});

window.addEventListener('load', () => {
    if (window.lucide) lucide.createIcons();
});

document.addEventListener('DOMContentLoaded', () => {
    // --- Essay Generator Logic ---
    const generatorForm = document.getElementById('generatorForm');
    const genTopic = document.getElementById('gen-topic');
    const genIdeas = document.getElementById('gen-ideas');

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
