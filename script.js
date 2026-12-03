// Простой скрипт для переключения активного состояния в нижнем меню
document.addEventListener('DOMContentLoaded', () => {
    const navItems = document.querySelectorAll('.nav-item');

    navItems.forEach(item => {
        item.addEventListener('click', function(e) {
            e.preventDefault(); // Убираем переход по ссылке
            
            // Удаляем класс active у всех
            navItems.forEach(nav => nav.classList.remove('active'));
            
            // Добавляем класс active нажатому
            this.classList.add('active');
        });
    });
});
