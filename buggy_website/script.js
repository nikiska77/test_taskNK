// Функциональный баг: форма не отправляется
document.getElementById("broken-form").addEventListener("submit", (e) => {
    e.preventDefault();  // Ошибка: забыли убрать preventDefault()
    alert("Form submitted!");  // Это сообщение никогда не появится
});

// Кнопка с визуальным багом работает, но цвет неправильный
document.getElementById("color-button").addEventListener("click", () => {
    alert("Button clicked!");
});