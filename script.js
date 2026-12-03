// Глобальные переменные состояния
let userBalance = 4.00;
const balanceDisplay = document.getElementById('user-balance');
const caseScreen = document.getElementById('case-screen');
const mainMenu = document.getElementById('main-menu');
const caseTitle = document.getElementById('case-title');
const openBtn = document.getElementById('open-btn');
const openCost = document.getElementById('open-cost');
const prizeDisplay = document.getElementById('prize-display');
const prizeResultText = document.getElementById('prize-result-text');
const dropsList = document.getElementById('drops-list');

// Данные кейсов (шансы и призы)
const casesData = {
    'free': {
        title: 'Бесплатный кейс',
        cost: 0,
        // 60% шанс "ничего", остальные призы равномерно
        items: [
            { value: 10, chance: 8 },
            { value: 20, chance: 8 },
            { value: 30, chance: 8 },
            { value: 40, chance: 8 },
            { value: 50, chance: 8 },
            { value: 'nothing', chance: 60 }
        ]
    },
    'floor': {
        title: 'FLOOR',
        cost: 125,
        items: [
            { value: 20, chance: 12 },
            { value: 30, chance: 12 },
            { value: 40, chance: 12 },
            { value: 50, chance: 12 },
            { value: 60, chance: 12 },
            { value: 70, chance: 10 },
            { value: 80, chance: 10 },
            { value: 90, chance: 10 },
            { value: 'nothing', chance: 10 }
        ]
    }
};

let currentCaseId = null;
let isSpinning = false;

// Функция обновления баланса
function updateBalance(amount) {
    userBalance += amount;
    balanceDisplay.textContent = userBalance.toFixed(2);
}

// Открытие меню кейса
function openCaseMenu(caseId) {
    currentCaseId = caseId;
    const caseData = casesData[caseId];
    
    caseTitle.textContent = caseData.title;
    openCost.textContent = caseData.cost;
    
    // Блокируем кнопку если не хватает денег
    if (userBalance < caseData.cost) {
        openBtn.disabled = true;
        openBtn.innerHTML = 'Недостаточно звезд';
    } else {
        openBtn.disabled = false;
        openBtn.innerHTML = `Открыть за <span id="open-cost">${caseData.cost}</span> <i class="fa-solid fa-star"></i>`;
    }

    // Сброс экрана приза
    prizeDisplay.innerHTML = '<i class="fa-solid fa-gift" style="font-size: 80px; color: #334155;"></i>';
    prizeDisplay.classList.remove('win');
    prizeResultText.textContent = 'Нажмите "Открыть"';
    prizeResultText.style.color = 'var(--text-muted)';

    // Генерация иконок возможного дропа
    dropsList.innerHTML = '';
    caseData.items.forEach(item => {
        const div = document.createElement('div');
        div.className = 'drop-item';
        if (item.value === 'nothing') {
            div.innerHTML = '<i class="fa-solid fa-xmark"></i>';
        } else {
            div.innerHTML = `${item.value} ⭐`;
        }
        dropsList.appendChild(div);
    });

    // Показ экрана
    mainMenu.style.display = 'none';
    caseScreen.classList.add('active');
}

// Закрытие меню кейса
function closeCaseMenu() {
    if (isSpinning) return; // Нельзя закрыть во время крутки
    caseScreen.classList.remove('active');
    mainMenu.style.display = 'block';
    currentCaseId = null;
}

// Функция взвешенного рандома
function getRandomItem(items) {
    const totalChance = items.reduce((sum, item) => sum + item.chance, 0);
    let random = Math.random() * totalChance;
    for (let item of items) {
        if (random < item.chance) return item;
        random -= item.chance;
    }
    return items[0]; // Fallback
}

// Логика прокрутки кейса
function spinCase() {
    if (isSpinning || !currentCaseId) return;
    const caseData = casesData[currentCaseId];

    // Проверка баланса
    if (userBalance < caseData.cost) {
        alert('Недостаточно средств!');
        return;
    }

    isSpinning = true;
    openBtn.disabled = true;
    
    // Списываем деньги
    if (caseData.cost > 0) {
        updateBalance(-caseData.cost);
    }

    // Анимация "крутки"
    let spins = 0;
    const spinInterval = setInterval(() => {
        prizeDisplay.innerHTML = '<i class="fa-solid fa-gift" style="font-size: 80px; color: #64748b; transform: scale(0.8);"></i>';
        prizeResultText.textContent = 'Открываем...';
        prizeResultText.style.color = 'var(--text-main)';
        spins++;

        if (spins > 10) {
            clearInterval(spinInterval);
            showFinalResult(caseData);
        }
    }, 100);
}

// Показ финального результата
function showFinalResult(caseData) {
    const result = getRandomItem(caseData.items);
    
    if (result.value === 'nothing') {
        prizeDisplay.innerHTML = '<i class="fa-solid fa-face-frown" style="font-size: 80px; color: #ef4444;"></i>';
        prizeResultText.textContent = 'Пусто :(';
        prizeResultText.style.color = '#ef4444';
        prizeDisplay.classList.remove('win');
    } else {
        prizeDisplay.innerHTML = `<span style="font-size: 60px; font-weight: bold; color: #fbbf24;">${result.value} ⭐</span>`;
        prizeResultText.textContent = `Вы выиграли ${result.value} звезд!`;
        prizeResultText.style.color = '#fbbf24';
        prizeDisplay.classList.add('win');
        
        // Начисляем выигрыш
        updateBalance(result.value);
    }

    isSpinning = false;
    
    // Обновляем кнопку (проверка на след. игру)
    if (userBalance < caseData.cost) {
        openBtn.disabled = true;
        openBtn.innerHTML = 'Недостаточно звезд';
    } else {
        openBtn.disabled = false;
        openBtn.innerHTML = `Открыть за <span id="open-cost">${caseData.cost}</span> <i class="fa-solid fa-star"></i>`;
    }
}
