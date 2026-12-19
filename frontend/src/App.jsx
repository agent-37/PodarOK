import React, { useState, useEffect, useLayoutEffect, useRef } from 'react';
import {
  Gift,
  Heart,
  ShoppingBag,
  Sparkles,
  Bell,
  User,
  LogOut,
  SlidersHorizontal,
  Plus,
  Minus,
  Trash2,
  CheckCircle2,
  AlertCircle,
  ArrowDown,
  Package,
  X,
  ChevronRight,
  ChevronDown,
} from 'lucide-react';
import { userApi, catalogApi, orderApi } from './api';

// Хук для плавного появления секций при прокрутке
function useReveal() {
  useEffect(() => {
    const els = document.querySelectorAll('.reveal');
    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add('is-visible');
          }
        });
      },
      { threshold: 0.08 }
    );
    els.forEach((el) => io.observe(el));
    return () => io.disconnect();
  });
}

export default function App() {
  useReveal();

  // Пользователь (Ф-01, Ф-02)
  const [user, setUser] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem('podarok_user')) || null;
    } catch {
      return null;
    }
  });

  // Навигация по экранам
  const [activeTab, setActiveTab] = useState('catalog'); // catalog | recommendations | favorites | cart | orders
  const catalogSectionRef = useRef(null);

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: 'instant' });
  }, [activeTab]);
  

  // Каталог и фильтры (Ф-03, Ф-04, Ф-05)
  const [categories, setCategories] = useState([]);
  const [gifts, setGifts] = useState([]);
  const [catalogTitle, setCatalogTitle] = useState('Каталог подарков');
  const [recommendations, setRecommendations] = useState([]);
  const [loadingCatalog, setLoadingCatalog] = useState(false);
  const [catalogError, setCatalogError] = useState('');

  // Параметры фильтра слева (Ф-04)
  const [filterMode, setFilterMode] = useState('all'); // all | profile | categories
  const [filterGender, setFilterGender] = useState(false); // false = женский, true = мужской
  const [filterAge, setFilterAge] = useState(30); // контрольный пример: 30 лет
  const [selectedCategories, setSelectedCategories] = useState([]);


  // Личные списки (Ф-06, Ф-07, Ф-09, Ф-10)
  const [favoriteIds, setFavoriteIds] = useState([]);
  const [favoriteGifts, setFavoriteGifts] = useState([]);
  const [cart, setCart] = useState([]);
  const [clearing, setClearing] = useState(false);
  const [orders, setOrders] = useState([]);
  const [expandedOrder, setExpandedOrder] = useState(null);
  const [notifications, setNotifications] = useState([]);
  const [showNotifDropdown, setShowNotifDropdown] = useState(false);

  // Модальные окна
  const [authModal, setAuthModal] = useState(null); // 'login' | 'register' | null
  const [selectedGiftModal, setSelectedGiftModal] = useState(null);
  const [toast, setToast] = useState(null);

  const showToast = (text, type = 'success') => {
    setToast({ text, type });
    setTimeout(() => setToast(null), 3500);
  };

  // Загрузка категорий и всех подарков при старте (Ф-03)
  useEffect(() => {
    loadInitialCatalog();
  }, []);

  // Загрузка личных данных при входе (Ф-06, Ф-07, Ф-09, Ф-10)
  useEffect(() => {
    if (user?.id) {
      syncUserData(user.id);
      loadRecommendations(user);
    } else {
      setFavoriteIds([]);
      setFavoriteGifts([]);
      setCart([]);
      setOrders([]);
      setNotifications([]);
    }
  }, [user]);

  async function loadInitialCatalog() {
    setLoadingCatalog(true);
    setCatalogError('');
    try {
      const [cats, allGifts] = await Promise.all([
        catalogApi.getCategories(),
        catalogApi.getAllGifts(),
      ]);
      setCategories(cats || []);
      setGifts(allGifts || []);
      setCatalogTitle('Каталог подарков');
    } catch (err) {
      setCatalogError(err.message);
    } finally {
      setLoadingCatalog(false);
    }
  }

  async function syncUserData(userId) {
    try {
      const [favIds, cartItems, orderList, notifList] = await Promise.all([
        orderApi.getFavorites(userId).catch(() => []),
        orderApi.getCart(userId).catch(() => []),
        orderApi.getOrders(userId).catch(() => []),
        orderApi.getNotifications(userId).catch(() => []),
      ]);
      setFavoriteIds(favIds || []);
      setCart(cartItems || []);
      setOrders(orderList || []);
      setNotifications(notifList || []);

      if (favIds && favIds.length > 0) {
        const detailed = await Promise.all(
          favIds.map((id) => catalogApi.getGiftById(id).catch(() => null))
        );
        setFavoriteGifts(detailed.filter(Boolean));
      } else {
        setFavoriteGifts([]);
      }
    } catch (e) {
      console.error(e);
    }
  }

  // Применение фильтров слева (Ф-04)
  async function applyFilters(e) {
    if (e) e.preventDefault();
    setLoadingCatalog(true);
    setCatalogError('');
    try {
      if (filterMode === 'profile') {
        const res = await catalogApi.getGiftsByProfile(filterGender, Number(filterAge));
        setGifts(res || []);
        setCatalogTitle(
          `Подборка: ${filterGender ? 'Мужчине' : 'Женщине'}, ${filterAge} лет`
);
      } else if (filterMode === 'categories') {
        if (selectedCategories.length === 0) {
          showToast('Выберите хотя бы одну категорию', 'error');
          setLoadingCatalog(false);
          return;
        }
        const res = await catalogApi.getGiftsByCategories(selectedCategories);
        const unique = Array.from(new Map(res.map((g) => [g.id, g])).values());
        setGifts(unique);
        setCatalogTitle('Подарки по категориям');
      } else {
        await loadInitialCatalog();
      }
    } catch (err) {
      setCatalogError(err.message);
    } finally {
      setLoadingCatalog(false);
    }
  }

  // Загрузка рекомендаций (Ф-05)
  async function loadRecommendations(currentUser = user, customGender = null, customAge = null) {
    const g = customGender !== null ? customGender : currentUser?.gender ?? false;
    const a = customAge !== null ? customAge : currentUser?.age ?? 30;
    try {
      const res = await catalogApi.getGiftsByProfile(g, a);
      setRecommendations(res || []);
    } catch {
      setRecommendations([]);
    }
  }

  // Действия с избранным (Ф-06)
  async function toggleFavorite(giftId) {
    if (!user) {
      setAuthModal('login');
      showToast('Войдите, чтобы сохранять подарки в избранное', 'error');
      return;
    }
    const exists = favoriteIds.includes(giftId);
    try {
      if (exists) {
        await orderApi.removeFavorite(user.id, giftId);
        showToast('Удалено из избранного');
      } else {
        await orderApi.addFavorite(user.id, giftId);
        showToast('Добавлено в избранное');
      }
      await syncUserData(user.id);
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  // Действия с корзиной (Ф-07)
  async function handleAddToCart(giftId) {
    if (!user) {
      setAuthModal('login');
      showToast('Войдите, чтобы добавлять товары в корзину', 'error');
      return;
    }
    try {
      await orderApi.addToCart(user.id, giftId, 1);
      await syncUserData(user.id);
      showToast('Подарок добавлен в корзину');
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  async function handleUpdateCartCount(cartId, newCount) {
    if (newCount < 1) return;
    try {
      await orderApi.updateCartItem(user.id, cartId, newCount);
      await syncUserData(user.id);
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  async function handleClearCart() {
  if (clearing || !cart.length) return;

  if (!window.confirm('Удалить все товары из корзины?')) return;

  setClearing(true);
  const removed = new Set();

  for (const item of cart) {
    try {
      await orderApi.deleteCartItem(user.id, item.id);
      removed.add(item.id);
    } catch {
      continue;
    }
  }

  setCart(current => current.filter(item => !removed.has(item.id)));
  setClearing(false);

  if (removed.size === cart.length) {
    showToast('Корзина очищена');
  } else {
    showToast('Не удалось удалить все товары. Попробуйте ещё раз.', 'error');
  }
}

  async function handleDeleteCartItem(cartId) {
    try {
      await orderApi.deleteCartItem(user.id, cartId);
      await syncUserData(user.id);
      showToast('Позиция удалена из корзины');
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  // Просмотр деталей заказа (Ф-09)
  async function handleToggleOrderDetail(orderId) {
    if (expandedOrder?.id === orderId) {
      setExpandedOrder(null);
      return;
    }
    try {
      const detail = await orderApi.getOrderDetail(user.id, orderId);
      setExpandedOrder(detail);
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  function handleLogout() {
    localStorage.removeItem('podarok_user');
    setUser(null);
    setActiveTab('catalog');
    showToast('Вы вышли из аккаунта');
  }

  const totalCartItems = cart.reduce((acc, item) => acc + item.item_count, 0);
  const totalCartCost = cart.reduce(
    (acc, item) => acc + (item.total ?? (item.gift_price || 0) * item.item_count),
    0
  );

  const scrollToCatalog = () => {
  setActiveTab('catalog');

  setTimeout(() => {
    const catalog = catalogSectionRef.current;
    const menu = document.querySelector('.navbar');

    if (!catalog || !menu) return;

    window.scrollBy({
      top: catalog.getBoundingClientRect().top - menu.offsetHeight - 23,
      behavior: 'smooth',
    });
  }, 50);
};

  return (
    <div className="app-shell">
      {/* Всплывающие уведомления */}
      {toast && (
        <div className={`toast toast--${toast.type}`}>
          {toast.type === 'success' ? <CheckCircle2 size={18} /> : <AlertCircle size={18} />}
          <span>{toast.text}</span>
        </div>
      )}

      {/* Фиксированная стеклянная шапка */}
      <header className="navbar">
        <div className="container navbar__inner">
          <button
            className="brand"
            onClick={() => {
              setActiveTab('catalog');
              window.scrollTo({ top: 0, behavior: 'smooth' });
            }}
          >
            <span className="brand__badge">
              <Gift size={20} />
            </span>
            <span className="brand__name">
              Podar<span className="brand__accent">Ok</span>
            </span>
          </button>

          <nav className="nav-links">
            <button
              className={`nav-link ${activeTab === 'catalog' ? 'is-active' : ''}`}
              onClick={scrollToCatalog}
            >
              Каталог
            </button>
            <button
              className={`nav-link ${activeTab === 'recommendations' ? 'is-active' : ''}`}
              onClick={() => {
                setActiveTab('recommendations');
                loadRecommendations();
              }}
            >
              <Sparkles size={15} />
              Рекомендации
            </button>
            <button
              className={`nav-link ${activeTab === 'favorites' ? 'is-active' : ''}`}
              onClick={() => setActiveTab('favorites')}
            >
              Избранное
              {favoriteIds.length > 0 && <span className="pill-count">{favoriteIds.length}</span>}
            </button>
            <button
              className={`nav-link ${activeTab === 'cart' ? 'is-active' : ''}`}
              onClick={() => setActiveTab('cart')}
            >
              Корзина
              {totalCartItems > 0 && (
                <span className="pill-count pill-count--lime">{totalCartItems}</span>
              )}
            </button>
            {user && (
              <button
                className={`nav-link ${activeTab === 'orders' ? 'is-active' : ''}`}
                onClick={() => setActiveTab('orders')}
              >
                Заказы
              </button>
            )}
          </nav>

          <div className="nav-actions">
            {user && (
              <div className="notif-wrapper">
                <button
                  className="icon-btn"
                  title="Уведомления (Ф-10)"
                  onClick={() => setShowNotifDropdown((v) => !v)}
                >
                  <Bell size={19} />
                  {notifications.length > 0 && <span className="notif-dot" />}
                </button>

                {showNotifDropdown && (
                  <div className="notif-popover">
                    <div className="notif-popover__head">
                      <span>Уведомления</span>
                      <button onClick={() => setShowNotifDropdown(false)}>
                        <X size={16} />
                      </button>
                    </div>
                    {notifications.length === 0 ? (
                      <p className="notif-empty">Новых уведомлений пока нет</p>
                    ) : (
                      <ul className="notif-list">
                        {notifications.map((n) => (
                          <li key={n.id} className="notif-item">
                            <p>{n.item_value || 'Заказ успешно оформлен'}</p>
                            <small>{n.notification_date || ''}</small>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </div>
            )}

            {user ? (
              <div className="user-chip">
                <User size={16} />
                <span>{user.first_name || user.email}</span>
                <button className="logout-btn" onClick={handleLogout} title="Выйти">
                  <LogOut size={15} />
                </button>
              </div>
            ) : (
              <div className="auth-buttons">
                <button className="btn btn--ghost" onClick={() => setAuthModal('login')}>
                  Войти
                </button>
                <button className="btn btn--lime" onClick={() => setAuthModal('register')}>
                  Регистрация
                </button>
              </div>
            )}
          </div>
        </div>
      </header>

      {/* HERO-ЭКРАН с плавным переходом вниз (только на вкладке Каталог) */}
      {activeTab === 'catalog' && (
        <section className="hero">
          <div className="hero__glow hero__glow--purple" />
          <div className="hero__glow hero__glow--lime" />
          <div className="container hero__content">
            <div className="hero__tag">
              <Sparkles size={14} /> Персональный подбор без мук выбора
            </div>
            <h1 className="hero__title">
              Идеальный подарок
              <br />
              <span className="hero__title-accent">попадает точно в цель</span>
            </h1>
            <p className="hero__subtitle">
              Укажите пол и возраст получателя — система отфильтрует каталог и соберёт
              актуальные идеи для семьи, друзей и коллег за пару секунд.
            </p>
            <div className="hero__cta-row">
              <button className="btn btn--lime btn--lg" onClick={scrollToCatalog}>
                Подобрать подарок <ArrowDown size={18} />
              </button>
              <button
                className="btn btn--outline btn--lg"
                onClick={() => {
                  setActiveTab('recommendations');
                  loadRecommendations();
                }}
              >
                Открыть рекомендации
              </button>
            </div>

            <div className="hero__metrics">
              <div className="metric-card">
                <strong>За 30 секунд</strong>
                <span>Умный подбор по возрасту и полу получателя</span>
              </div>
              <div className="metric-card">
                <strong>100% в точку</strong>
                <span>Только проверенные идеи без банальных сувениров</span>
              </div>
              <div className="metric-card">
                <strong>В 1 клик</strong>
                <span>От сохранения в вишлист до доставки курьером</span>
              </div>
            </div>
          </div>
        </section>
      )}

      {/* ОСНОВНАЯ ОБЛАСТЬ */}
      <main className="main-content">
        <div className="container" ref={catalogSectionRef}>
          {/* ЭКРАН 1: КАТАЛОГ + ПАНЕЛЬ ФИЛЬТРОВ СЛЕВА (Ф-03, Ф-04) */}
          {activeTab === 'catalog' && (
            <div className="catalog-layout reveal">
              {/* Панель фильтров слева (по ТЗ разд. 6) */}
              <aside className="filter-sidebar">
                <div className="filter-sidebar__header">
                  <SlidersHorizontal size={18} />
                  <h2>Подбор подарка</h2>
                </div>

                <form onSubmit={applyFilters} className="filter-form">
                  <div className="filter-group">
                    <label className="filter-label">Режим показа</label>
                    <div className="segmented">
                      <button
                        type="button"
                        className={filterMode === 'all' ? 'is-active' : ''}
                        onClick={() => {
                          setFilterMode('all');
                          loadInitialCatalog();
                        }}
                      >
                        Все
                      </button>
                      <button
                        type="button"
                        className={filterMode === 'profile' ? 'is-active' : ''}
                        onClick={() => setFilterMode('profile')}
                      >
                        Кому
                      </button>
                      <button
                        type="button"
                        className={filterMode === 'categories' ? 'is-active' : ''}
                        onClick={() => setFilterMode('categories')}
                      >
                        Категории
                      </button>
                    </div>
                  </div>

                  {filterMode === 'profile' && (
                    <>
                      <div className="filter-group">
                        <label className="filter-label">Пол получателя</label>
                        <div className="gender-grid">
                          <button
                            type="button"
                            className={`choice-pill ${filterGender === false ? 'is-selected' : ''}`}
                            onClick={() => setFilterGender(false)}
                          >
                            Женский
                          </button>
                          <button
                            type="button"
                            className={`choice-pill ${filterGender === true ? 'is-selected' : ''}`}
                            onClick={() => setFilterGender(true)}
                          >
                            Мужской
                          </button>
                        </div>
                      </div>

                      <div className="filter-group">
                        <div className="filter-label-row">
                          <label className="filter-label">Возраст получателя</label>
                          <span className="age-badge">{filterAge} лет</span>
                        </div>
                        <input
                          type="range"
                          min="0"
                          max="100"
                          value={filterAge}
                          onChange={(e) => setFilterAge(Number(e.target.value))}
                          className="range-slider"
                        />
                        <input
                          type="number"
                          min="0"
                          max="120"
                          value={filterAge}
                          onChange={(e) => setFilterAge(Number(e.target.value))}
                          className="input-field"
                        />
                      </div>

                      <button type="submit" className="btn btn--lime btn--full">
                        Применить параметры
                      </button>
                    </>
                  )}

                  {filterMode === 'categories' && (
                    <>
                      <div className="filter-group">
                        <label className="filter-label">Категории подарков</label>
                        {categories.length === 0 ? (
                          <p className="muted-text">Категории пока не добавлены</p>
                        ) : (
                          <div className="checkbox-list">
                            {categories.map((cat) => {
                              const checked = selectedCategories.includes(cat.id);
                              return (
                                <label key={cat.id} className="checkbox-item">
                                  <input
                                    type="checkbox"
                                    checked={checked}
                                    onChange={() => {
                                      setSelectedCategories((prev) =>
                                        checked
                                          ? prev.filter((id) => id !== cat.id)
                                          : [...prev, cat.id]
                                      );
                                    }}
                                  />
                                  <span>{cat.name}</span>
                                </label>
                              );
                            })}
                          </div>
                        )}
                      </div>
                      <button type="submit" className="btn btn--lime btn--full">
                        Показать выбранное
                      </button>
                    </>
                  )}

                  {filterMode === 'all' && (
                    <p className="filter-hint">
                      Переключитесь на вкладку <strong>«Кому»</strong>, чтобы подобрать подарок по
                      полу и возрасту (например: Женский, 30 лет).
                    </p>
                  )}
                </form>
              </aside>

              {/* Основная область с товарами справа */}
              <section className="catalog-main">
                <div className="section-head">
                  <div>
                    <h2>
                      {catalogTitle}
                    </h2>
                    <p className="muted-text">Найдено позиций: {gifts.length}</p>
                  </div>
                </div>

                {loadingCatalog ? (
                  <div className="state-box">Загружаем подборку подарков...</div>
                ) : catalogError ? (
                  <div className="state-box state-box--error">
                    <AlertCircle size={28} />
                    <p>{catalogError}</p>
                    <button className="btn btn--purple" onClick={loadInitialCatalog}>
                      Повторить запрос
                    </button>
                  </div>
                ) : gifts.length === 0 ? (
                  <div className="state-box">
                    <Gift size={36} />
                    <h3>Подходящих товаров не найдено</h3>
                    <p>
                      В базе пока нет подарков под заданные критерии или каталог ещё пуст.
                      Попробуйте изменить параметры фильтра слева.
                    </p>
                    {filterMode !== 'all' && (
                      <button
                        className="btn btn--lime"
                        onClick={() => {
                          setFilterMode('all');
                          loadInitialCatalog();
                        }}
                      >
                        Сбросить фильтры
                      </button>
                    )}
                  </div>
                ) : (
                  <div className="gifts-grid">
                    {gifts.map((gift) => (
                      <GiftCard
                        key={gift.id}
                        gift={gift}
                        isFavorite={favoriteIds.includes(gift.id)}
                        onToggleFavorite={() => toggleFavorite(gift.id)}
                        onAddToCart={() => handleAddToCart(gift.id)}
                        onOpenDetails={() => setSelectedGiftModal(gift)}
                      />
                    ))}
                  </div>
                )}
              </section>
            </div>
          )}

          {/* ЭКРАН 2: РЕКОМЕНДАЦИИ (Ф-05) */}
          {activeTab === 'recommendations' && (
            <RecommendationsView
              user={user}
              recommendations={recommendations}
              onRefresh={(g, a) => loadRecommendations(user, g, a)}
              favoriteIds={favoriteIds}
              onToggleFavorite={toggleFavorite}
              onAddToCart={handleAddToCart}
              onOpenDetails={setSelectedGiftModal}
            />
          )}

          {/* ЭКРАН 3: ИЗБРАННОЕ (Ф-06) */}
          {activeTab === 'favorites' && (
            <section className="page-section reveal is-visible">
              <div className="section-head">
                <h2>Избранные подарки</h2>
                <span className="muted-text">Сохранено: {favoriteGifts.length}</span>
              </div>

              {!user ? (
                <div className="state-box">
                  <Heart size={36} />
                  <h3>Войдите в аккаунт</h3>
                  <p>Авторизуйтесь, чтобы просматривать и сохранять личный список избранного.</p>
                  <button className="btn btn--lime" onClick={() => setAuthModal('login')}>
                    Войти
                  </button>
                </div>
              ) : favoriteGifts.length === 0 ? (
                <div className="state-box">
                  <Heart size={36} />
                  <h3>В избранном пока пусто</h3>
                  <p>Нажимайте на сердечко на карточках в каталоге, чтобы сохранить идеи сюда.</p>
                  <button className="btn btn--purple" onClick={() => setActiveTab('catalog')}>
                    Перейти в каталог
                  </button>
                </div>
              ) : (
                <div className="gifts-grid">
                  {favoriteGifts.map((gift) => (
                    <GiftCard
                      key={gift.id}
                      gift={gift}
                      isFavorite={true}
                      onToggleFavorite={() => toggleFavorite(gift.id)}
                      onAddToCart={() => handleAddToCart(gift.id)}
                      onOpenDetails={() => setSelectedGiftModal(gift)}
                    />
                  ))}
                </div>
              )}
            </section>
          )}

          {/* ЭКРАН 4: КОРЗИНА И ОФОРМЛЕНИЕ ЗАКАЗА (Ф-07, Ф-08) */}
          {activeTab === 'cart' && (
            <CartAndCheckoutView
              user={user}
              cart={cart}
              totalCost={totalCartCost}
              onLoginClick={() => setAuthModal('login')}
              onUpdateCount={handleUpdateCartCount}
              onDeleteItem={handleDeleteCartItem}
              onClearCart={handleClearCart}
              clearing={clearing}
              onOrderSuccess={async () => {
                await syncUserData(user.id);
                setActiveTab('orders');
                showToast('Заказ успешно оформлен! Уведомление создано.');
              }}
              showToast={showToast}
            />
          )}

          {/* ЭКРАН 5: МОИ ЗАКАЗЫ (Ф-09) */}
          {activeTab === 'orders' && (
            <section className="page-section reveal is-visible">
              <div className="section-head">
                <h2>История заказов</h2>
                <span className="muted-text">Всего заказов: {orders.length}</span>
              </div>

              {!user ? (
                <div className="state-box">
                  <Package size={36} />
                  <h3>Доступно после входа</h3>
                  <button className="btn btn--lime" onClick={() => setAuthModal('login')}>
                    Войти
                  </button>
                </div>
              ) : orders.length === 0 ? (
                <div className="state-box">
                  <Package size={36} />
                  <h3>У вас пока нет оформленных заказов</h3>
                  <p>Выберите подарки в каталоге и оформите первый заказ через корзину.</p>
                  <button className="btn btn--purple" onClick={() => setActiveTab('catalog')}>
                    В каталог
                  </button>
                </div>
              ) : (
                <div className="orders-list">
                  {orders.map((ord) => (
                    <div key={ord.id} className="order-card">
                      <div className="order-card__top">
                        <div>
                          <span className="order-id">Заказ #{ord.id}</span>
                          <span className="order-status">{ord.status || 'Создан'}</span>
                        </div>
                        <div className="order-meta">
                          <span>Получатель: {ord.recipient_name || '—'}</span>
                          <span>Доставка: {ord.delivery_date || '—'}</span>
                          <strong>{ord.order_cost ?? 0} ₽</strong>
                        </div>
                        <button
                          className="btn btn--outline btn--sm"
                          onClick={() => handleToggleOrderDetail(ord.id)}
                        >
                          {expandedOrder?.id === ord.id ? 'Скрыть состав' : 'Состав заказа'}
                          <ChevronRight size={16} />
                        </button>
                      </div>

                      {expandedOrder?.id === ord.id && (
                        <div className="order-details">
                          <h4>Позиции заказа:</h4>
                          {expandedOrder.items?.length > 0 ? (
                            <ul>
                              {expandedOrder.items.map((item, idx) => (
                                <li key={idx}>
                                  <span>
                                    {item.gift_name || `Подарок #${item.gift_id}`} ×{' '}
                                    {item.item_count} шт.
                                  </span>
                                  <strong>{item.gift_price} ₽</strong>
                                </li>
                              ))}
                            </ul>
                          ) : (
                            <p className="muted-text">Нет данных по позициям</p>
                          )}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}
        </div>
      </main>

      {/* МОДАЛКА ДЕТАЛЬНОЙ КАРТОЧКИ ТОВАРА (Ф-03) */}
      {selectedGiftModal && (
        <div className="modal-backdrop" onClick={() => setSelectedGiftModal(null)}>
          <div className="modal-card modal-card--wide" onClick={(e) => e.stopPropagation()}>
            <button className="modal-close" aria-label="Закрыть карточку" onClick={() => setSelectedGiftModal(null)}>
              <X size={20} />
            </button>
            <div className="gift-modal-grid">
              <GiftGallery
                key={selectedGiftModal.id}
                gift={selectedGiftModal}
              />
              <div className="gift-modal-info">
                <GiftSummary key={selectedGiftModal.id} gift={selectedGiftModal} />
                <div className="gift-modal-actions">
                  <div className="gift-modal-price">
                    {selectedGiftModal.price.toLocaleString('ru-RU')} ₽
                  </div>
                  <button
                    className="btn btn--lime btn--lg"
                    onClick={() => {
                      handleAddToCart(selectedGiftModal.id);
                      setSelectedGiftModal(null);
                    }}
                  >
                    <ShoppingBag size={18} /> В корзину
                  </button>
                  <button
                    className={`btn btn--outline btn--lg ${
                      favoriteIds.includes(selectedGiftModal.id) ? 'is-fav' : ''
                    }`}
                    aria-label="В избранное"
                    aria-pressed={favoriteIds.includes(selectedGiftModal.id)}
                    onClick={() => toggleFavorite(selectedGiftModal.id)}
                  >
                    <Heart
                      size={18}
                      fill={favoriteIds.includes(selectedGiftModal.id) ? 'currentColor' : 'none'}
                    />
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* МОДАЛКА АВТОРИЗАЦИИ И РЕГИСТРАЦИИ (Ф-01, Ф-02) */}
      {authModal && (
        <AuthModal
          mode={authModal}
          onSwitchMode={setAuthModal}
          onClose={() => setAuthModal(null)}
          onSuccess={(userData) => {
            localStorage.setItem('podarok_user', JSON.stringify(userData));
            setUser(userData);
            setAuthModal(null);
            showToast(`Добро пожаловать, ${userData.first_name || userData.email}!`);
          }}
          showToast={showToast}
        />
      )}

      <footer className="footer">
        <div className="container footer__inner">
          <div>
            <strong>PodarOk</strong> — сервис персонального подбора и заказа подарков
          </div>
        </div>
      </footer>
    </div>
  );
}

// --- Карточка подарка ---
function GiftCard({ gift, isFavorite, onToggleFavorite, onAddToCart, onOpenDetails }) {
  const photoUrl = gift.photos?.[0]?.photo_url;

  return (
    <article className="gift-card">
      <div className="gift-card__media" onClick={onOpenDetails}>
        {photoUrl ? (
          <img src={photoUrl} alt={gift.name} loading="lazy" />
        ) : (
          <div className="gift-placeholder">
            <Gift size={40} />
          </div>
        )}
        <button
          type="button"
          className={`fav-btn ${isFavorite ? 'is-active' : ''}`}
          onClick={(e) => {
            e.stopPropagation();
            onToggleFavorite();
          }}
          title="В избранное"
        >
          <Heart size={18} fill={isFavorite ? 'currentColor' : 'none'} />
        </button>
      </div>

      <div className="gift-card__body">
        <div className="card-tags">
          {gift.categories?.map((cat) => (
            <span key={cat.id} className="tag">
              {cat.name}
            </span>
          ))}
        </div>
        <h3 className="gift-card__title" onClick={onOpenDetails}>
          {gift.name}
        </h3>
        <p className="gift-card__desc">{gift.description || 'Отличный вариант подарка'}</p>

        <div className="gift-card__footer">
          <span className="gift-card__price">{gift.price} ₽</span>
          <button type="button" className="btn btn--lime btn--sm" onClick={onAddToCart}>
            <ShoppingBag size={15} /> В корзину
          </button>
        </div>
      </div>
    </article>
  );
}

// --- Экран Рекомендаций (Ф-05) ---
function RecommendationsView({
  user,
  recommendations,
  onRefresh,
  favoriteIds,
  onToggleFavorite,
  onAddToCart,
  onOpenDetails,
}) {
  const [gender, setGender] = useState(user?.gender ?? false);
  const [age, setAge] = useState(user?.age ?? 30);

  function isValidAge(value) {
    return Number.isInteger(value) && value >= 0 && value <= 120;
}

  return (
    <section className="page-section reveal is-visible">
      <div className="section-head">
        <div>
          <h2>Персональные рекомендации</h2>
          <p className="muted-text">
            Подборка формируется серверным алгоритмом по профилю получателя
          </p>
        </div>
        <div className="rec-controls">
          <select
            value={gender ? 'true' : 'false'}
            onChange={(e) => {
              const g = e.target.value === 'true';
              setGender(g);
              if (isValidAge(age)){
                onRefresh(g, age)
              }
            }}
            className="input-field"
          >
            <option value="false">Для неё (Женский)</option>
            <option value="true">Для него (Мужской)</option>
          </select>
          <input
            type="number"
            min="0"
            max="120"
            value={age}
            onChange={(e) => {
              const a = e.target.value === '' ? '' : Number(e.target.value);
              setAge(a);

              if (isValidAge(a)) {
                onRefresh(gender, a);
              }
              
            }}
            className="input-field input-field--narrow"
          />
          <button className="btn btn--purple" disabled={!isValidAge(age)} onClick={() => onRefresh(gender, age)}>
            Обновить
          </button>
        </div>
      </div>

      {!isValidAge(age) ? (
        <div className="state-box">
          <Sparkles size={36} />
          <h3>Некорректный возраст</h3>
          <p>Введите целое число от 0 до 120 лет</p>
        </div>
      ) : recommendations.length === 0 ? (
        <div className='state-box'>
          <Sparkles size={36} />
          <h3>Рекомендации пока не сформированы</h3>
          <p>Для выбранных параметров пока нет подходящих подарков</p>
        </div>
      ) : (
        

        <div className="gifts-grid">
          {recommendations.map((gift) => (
            <GiftCard
              key={gift.id}
              gift={gift}
              isFavorite={favoriteIds.includes(gift.id)}
              onToggleFavorite={() => onToggleFavorite(gift.id)}
              onAddToCart={() => onAddToCart(gift.id)}
              onOpenDetails={() => onOpenDetails(gift)}
            />
          ))}
        </div>
      )}
    </section>
  );
}

// --- Определение даты по московскому времени ---
const deliveryCalendar = new Intl.DateTimeFormat('sv-SE', {
  timeZone: 'Europe/Moscow',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
});

function deliveryDay(daysAhead = 0) {
  return deliveryCalendar.format(Date.now() + daysAhead * 86400000);
}
// --- Экран Корзины и Оформления заказа (Ф-07, Ф-08) ---
function CartAndCheckoutView({
  user,
  cart,
  totalCost,
  onLoginClick,
  onUpdateCount,
  onDeleteItem,
  onClearCart,
  clearing,
  onOrderSuccess,
  showToast,
}) {
  const [recipientName, setRecipientName] = useState(user?.first_name || '');
  const [recipientEmail, setRecipientEmail] = useState(user?.email || '');
  const [recipientPhone, setRecipientPhone] = useState('');
  const [today, setToday] = useState(() => deliveryDay());
  const [deliveryDate, setDeliveryDate] = useState(() => deliveryDay(2));
  const [fromTime, setFromTime] = useState('12:00');
  const [toTime, setToTime] = useState('16:00');
  const [payMethod, setPayMethod] = useState('card');
  const [information, setInformation] = useState('');
  const [submitting, setSubmitting] = useState(false);

  if (!user) {
    return (
      <section className="page-section">
        <div className="state-box">
          <ShoppingBag size={36} />
          <h3>Войдите, чтобы управлять корзиной</h3>
          <button className="btn btn--lime" onClick={onLoginClick}>
            Войти
          </button>
        </div>
      </section>
    );
  }

  if (clearing) {
  return (
    <div className="state-box" role="status">
      Очищаем корзину…
    </div>
  );
}

  if (cart.length === 0) {
    return (
      <section className="page-section">
        <div className="state-box">
          <ShoppingBag size={36} />
          <h3>Ваша корзина пуста</h3>
          <p>Добавьте понравившиеся подарки из каталога, чтобы перейти к оформлению.</p>
        </div>
      </section>
    );
  }

  async function handleCheckout(e) {
    e.preventDefault();
    if (deliveryDate < deliveryDay()) {
      setToday(deliveryDay());
      showToast('Дата доставки не может быть в прошлом', 'error');
      return;
    }
    if (!recipientName.trim() || !recipientEmail.trim() || !recipientPhone.trim()) {
      showToast('Заполните все обязательные поля получателя', 'error');
      return;
    }
    setSubmitting(true);
    try {
      await orderApi.createOrder(user.id, {
        delivery_date: deliveryDate,
        from_delivery_time: `${fromTime}:00`,
        to_delivery_time: `${toTime}:00`,
        pay_method: payMethod,
        recipient_name: recipientName.trim(),
        recipient_email: recipientEmail.trim(),
        recipient_phone_number: recipientPhone.trim(),
        information: information.trim() || null,
      });
      await onOrderSuccess();
    } catch (err) {
      showToast(err.message, 'error');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="page-section checkout-grid">
      <div className="cart-box">
        <h2>Корзина ({cart.length})</h2>
        <button
          type="button"
          className="btn btn--outline btn--sm"
          disabled={submitting}
          onClick={onClearCart}
        >
  <Trash2 size={15} /> Очистить корзину
</button>
        <div className="cart-items">
          {cart.map((item) => (
            <div key={item.id} className="cart-row">
              <div className="cart-row__info">
                <h4>{item.gift_name || `Подарок #${item.gift_id}`}</h4>
                <span className="muted-text">{item.gift_price ?? 0} ₽ / шт.</span>
              </div>

              <div className="qty-control">
                <button
                  type="button"
                  disabled={item.item_count <= 1}
                  onClick={() => onUpdateCount(item.id, item.item_count - 1)}
                >
                  <Minus size={14} />
                </button>
                <span>{item.item_count}</span>
                <button
                  type="button"
                  onClick={() => onUpdateCount(item.id, item.item_count + 1)}
                >
                  <Plus size={14} />
                </button>
              </div>

              <div className="cart-row__total">
                <strong>{item.total ?? (item.gift_price || 0) * item.item_count} ₽</strong>
                <button
                  type="button"
                  className="icon-danger"
                  onClick={() => {
                    if (window.confirm(`Удалить «${item.gift_name}» из корзины?`)) {
                    onDeleteItem(item.id);
                    }
                  }}
                  title="Удалить"
                >
                  <Trash2 size={16} />
                </button>
              </div>
            </div>
          ))}
        </div>
        <div className="cart-summary">
          <span>Итого к оплате:</span>
          <strong>{totalCost} ₽</strong>
        </div>
      </div>

      <form className="checkout-form" onSubmit={handleCheckout}>
        <h2>Оформление заказа</h2>

        <label className="filter-label">Имя получателя *</label>
        <input
          type="text"
          required
          className="input-field"
          value={recipientName}
          onChange={(e) => setRecipientName(e.target.value)}
          placeholder="Иван Иванов"
        />

        <div className="two-cols">
          <div>
            <label className="filter-label">Email получателя *</label>
            <input
              type="email"
              required
              className="input-field"
              value={recipientEmail}
              onChange={(e) => setRecipientEmail(e.target.value)}
              placeholder="mail@example.com"
            />
          </div>
          <div>
            <label className="filter-label">Телефон *</label>
            <input
              type="tel"
              required
              className="input-field"
              value={recipientPhone}
              onChange={(e) => setRecipientPhone(e.target.value)}
              placeholder="+7 999 123-45-67"
            />
          </div>
        </div>

        <div className="three-cols">
          <div>
            <label className="filter-label">Дата доставки *</label>
            <input
              type="date"
              required
              className="input-field"
              min={today}
              onFocus={() => setToday(deliveryDay())}
              value={deliveryDate}
              onChange={(e) => {
                const value = e.target.value;

                if (value && value < deliveryDay()) {
                  showToast('Дата доставки не может быть в прошлом', 'error');
                  return;
                }

                setDeliveryDate(value);
              }}
            />
          </div>
          <div>
            <label className="filter-label">Время с *</label>
            <input
              type="time"
              required
              className="input-field"
              value={fromTime}
              onChange={(e) => setFromTime(e.target.value)}
            />
          </div>
          <div>
            <label className="filter-label">Время до *</label>
            <input
              type="time"
              required
              className="input-field"
              value={toTime}
              onChange={(e) => setToTime(e.target.value)}
            />
          </div>
        </div>

        <label className="filter-label">Способ оплаты *</label>
        <select
          className="input-field"
          value={payMethod}
          onChange={(e) => setPayMethod(e.target.value)}
        >
          <option value="card">Банковской картой онлайн</option>
          <option value="sbp">СБП (Система быстрых платежей)</option>
          <option value="cash">Наличными при получении</option>
        </select>

        <label className="filter-label">Комментарий / текст открытки</label>
        <textarea
          rows="2"
          className="input-field"
          value={information}
          onChange={(e) => setInformation(e.target.value)}
          placeholder="Пожелания к доставке или подпись на открытке"
        />

        <button type="submit" disabled={submitting} className="btn btn--lime btn--full btn--lg">
          {submitting ? 'Оформляем...' : `Подтвердить заказ на ${totalCost} ₽`}
        </button>
      </form>
    </section>
  );
}

// --- Модалка Входа / Регистрации (Ф-01, Ф-02) ---
function AuthModal({ mode, onSwitchMode, onClose, onSuccess, showToast }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [gender, setGender] = useState(null);
  const [dateOfBirth, setDateOfBirth] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const today = new Date();
  const todayDate = [
    today.getFullYear(),
    String(today.getMonth() + 1).padStart(2, '0'),
    String(today.getDate()).padStart(2, '0'),
  ].join('-');

  async function handleSubmit(e) {
    e.preventDefault();
    setError('');
    if (!email.trim().includes('@') || !password) {
      setError('Введите корректный email и пароль');
      return;
    }
    if (mode === 'register' && password.length < 6) {
      setError('Пароль должен быть не менее 6 символов');
      return;
    }
    if (mode === 'register' && dateOfBirth && dateOfBirth > todayDate) {
      setError('Дата рождения не может быть в будущем');
      return;
    }

    setLoading(true);
    try {
      if (mode === 'login') {
        const res = await userApi.login(email.trim(), password);
        onSuccess(res);
      } else {
        await userApi.register({
          email: email.trim(),
          password,
          first_name: firstName.trim() || null,
          last_name: lastName.trim() || null,
          gender,
          date_of_birth: dateOfBirth || null,
        });
        showToast('Регистрация успешна! Теперь выполните вход.');
        onSwitchMode('login');
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <button className="modal-close" onClick={onClose}>
          <X size={20} />
        </button>

        <div className="auth-tabs">
          <button
            className={mode === 'login' ? 'is-active' : ''}
            onClick={() => {
              setError('');
              onSwitchMode('login');
            }}
          >
            Вход
          </button>
          <button
            className={mode === 'register' ? 'is-active' : ''}
            onClick={() => {
              setError('');
              onSwitchMode('register');
            }}
          >
            Регистрация
          </button>
        </div>

        <form onSubmit={handleSubmit} className="auth-form">
          {error && <div className="form-error">{error}</div>}

          <label className="filter-label">Email *</label>
          <input
            type="email"
            required
            className="input-field"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="user@podarok.ru"
          />

          <label className="filter-label">Пароль *</label>
          <input
            type="password"
            required
            minLength={mode === 'register' ? 6 : undefined}
            className="input-field"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder={mode === 'register' ? 'Минимум 6 символов' : '••••••••'}
          />

          {mode === 'register' && (
            <>
              <div className="two-cols">
                <div>
                  <label className="filter-label">Имя</label>
                  <input
                    type="text"
                    className="input-field"
                    value={firstName}
                    onChange={(e) => setFirstName(e.target.value)}
                  />
                </div>
                <div>
                  <label className="filter-label">Фамилия</label>
                  <input
                    type="text"
                    className="input-field"
                    value={lastName}
                    onChange={(e) => setLastName(e.target.value)}
                  />
                </div>
              </div>

              <div className="two-cols">
                <div>
                  <label className="filter-label">Пол</label>
                  <select
                    className="input-field"
                    value={gender === null ? '' : String(gender)}
                    onChange={(e) => {
                      const value = e.target.value;
                      setGender(value === '' ? null : value === 'true');
                    }}
                  >
                    <option value=''>Не указан</option>
                    <option value="false">Женский</option>
                    <option value="true">Мужской</option>
                  </select>
                </div>
                <div>
                  <label className="filter-label">Дата рождения</label>
                  <input
                    type="date"
                    max={todayDate}
                    className="input-field"
                    value={dateOfBirth}
                    onChange={(e) => setDateOfBirth(e.target.value)}
                  />
                </div>
              </div>
            </>
          )}

          <button type="submit" disabled={loading} className="btn btn--lime btn--full">
            {loading ? 'Подождите...' : mode === 'login' ? 'Войти в аккаунт' : 'Создать аккаунт'}
          </button>
        </form>
      </div>
    </div>
  );
}

function GiftSummary({ gift }) {
  const description = gift.description?.trim() || 'Описание подарка пока не добавлено.';
  const [expanded, setExpanded] = useState(false);
  const [preview, setPreview] = useState(description);
  const areaRef = useRef(null);
  const measureRef = useRef(null);

  useLayoutEffect(() => {
    if (expanded) return;
    const area = areaRef.current;
    const measure = measureRef.current;
    const label = measure.lastElementChild;
    const sample = measure.firstElementChild;

    // Измеряем текст тем же шрифтом и с той же кнопкой, что в карточке.
    function fitText() {
      const height = area.clientHeight;
      label.hidden = true;
      sample.textContent = description;
      if (measure.scrollHeight <= height) {
        setPreview(description);
        return;
      }

      // Подбираем последнее целое слово, после которого помещается «Подробнее».
      label.hidden = false;
      const words = description.split(/\s+/);
      function excerpt(count) {
        const part = words.slice(0, count).join(' ');
        if (!part || /[.!?…]$/.test(part)) return part;
        return part.replace(/[,;:–—-]+$/, '').trimEnd() + '…';
      }
      let left = 0;
      let right = words.length;
      while (left < right) {
        const mid = Math.ceil((left + right) / 2);
        sample.textContent = excerpt(mid);
        if (measure.scrollHeight <= height) left = mid;
        else right = mid - 1;
      }
      setPreview(excerpt(left));
    }

    fitText();
    const observer = new ResizeObserver(fitText);
    observer.observe(area);
    document.fonts.addEventListener('loadingdone', fitText);
    return () => {
      observer.disconnect();
      document.fonts.removeEventListener('loadingdone', fitText);
    };
  }, [description, expanded]);

  function toggleDescription() {
    if (expanded) areaRef.current.closest('.gift-modal-grid').scrollTop = 0;
    setExpanded(!expanded);
  }

  return (
    <div className={`gift-modal-summary${expanded ? ' is-expanded' : ''}`}>
      <div>
        <div className="card-tags">
          {gift.categories?.map((c) => (
            <span key={c.id} className="tag">{c.name}</span>
          ))}
        </div>
        <h2>{gift.name}</h2>
      </div>
      <div className="gift-modal-desc" ref={areaRef}>
        <span id="gift-description">{expanded ? description : preview}</span>
        {preview !== description && (
          <button
            type="button"
            className="gift-modal-more"
            aria-expanded={expanded}
            aria-controls="gift-description"
            onClick={toggleDescription}
          >
            {expanded ? 'Свернуть' : 'Подробнее'} <ChevronDown size={16} />
          </button>
        )}
        <div className="gift-modal-measure" ref={measureRef} aria-hidden="true">
          <span />
          <span className="gift-modal-more">Подробнее <ChevronDown size={16} /></span>
        </div>
      </div>
    </div>
  );
}

// Галерея фотографий товара
function GiftGallery({ gift }) {
  const [index, setIndex] = useState(0);
  const urls = (gift.photos || []).map(p => p.photo_url).filter(Boolean);
  const photos = [...new Set(urls)];
  const count = photos.length;

  function move(step) {
    setIndex(i => (i + step + count) % count);
  }

  return (
    <div className="gift-gallery">
      <div className="gift-modal-img">
        {count > 0 ? (
          <img src={photos[index]} alt={gift.name} />
        ) : (
          <div className="gift-placeholder">
            <Gift size={56} />
          </div>
        )}
      </div>

      {count > 1 && (
        <div className="photo-controls">
          <button
            type="button"
            className="icon-btn"
            aria-label="Предыдущее фото"
            onClick={() => move(-1)}
          >
            <ChevronRight
              size={20}
              style={{ transform: 'rotate(180deg)' }}
            />
          </button>

          <span aria-live="polite">
            {index + 1} / {count}
          </span>

          <button
            type="button"
            className="icon-btn"
            aria-label="Следующее фото"
            onClick={() => move(1)}
          >
            <ChevronRight size={20} />
          </button>
        </div>
      )}
    </div>
  );
}
