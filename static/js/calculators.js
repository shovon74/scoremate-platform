/* ═══════════════════════════════════════════════════════════
   calculators.js — Band score calculator (/tools/band-score-calculator,
   templates/pages/band_calculator.html).
   Tabs switch .calc-content by data-tab: overall band from four bands,
   and Reading or Listening correct answers to a band.
   ═══════════════════════════════════════════════════════════ */
document.addEventListener('DOMContentLoaded', () => {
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
});
