import React, { useState, useEffect } from 'react';
import { useNavigate, useLocation, Link } from 'react-router-dom';
import { useAuth } from '../context/authContext';
import coffeeshopBg from '../assets/sign_page.webp';
import Button from '../components/ui/Button';
import Input from '../components/ui/Input';
import { cn } from '../utils/cn';
import PageLoadingShell from '../components/ui/PageLoadingShell';

const SOCIAL_LINKS = [
  {
    label: 'TikTok',
    href: 'https://www.tiktok.com/@vaegerys?_r=1&_t=ZS-93fKQupQptJ',
    icon: (
      <path d="M12.525.02c1.31-.02 2.61-.01 3.91-.02.08 1.53.63 3.09 1.75 4.17 1.12 1.11 2.7 1.62 4.24 1.79v4.03c-1.44-.05-2.89-.35-4.2-.97-.57-.26-1.1-.59-1.62-.93-.01 2.92.01 5.84-.02 8.75-.08 1.4-.54 2.79-1.35 3.94-1.31 1.92-3.58 3.17-5.91 3.21-1.43.08-2.86-.31-4.08-1.03-2.02-1.19-3.44-3.37-3.65-5.71-.02-.5-.03-1-.01-1.49.18-1.9 1.12-3.72 2.58-4.96 1.66-1.44 3.98-2.13 6.15-1.72.02 1.48-.04 2.96-.04 4.44-.99-.32-2.15-.23-3.02.37-.63.41-1.11 1.04-1.36 1.75-.21.51-.15 1.07-.14 1.61.24 1.64 1.82 3.02 3.5 2.87 1.12-.01 2.19-.66 2.77-1.61.19-.33.4-.67.41-1.06.1-1.79.06-3.57.07-5.36.01-4.03-.01-8.05.02-12.07z" />
    ),
  },
  {
    label: 'Instagram',
    href: 'https://www.instagram.com/mohammadfulvi?igsh=NXVhY3k1bXlnMzJr',
    icon: (
      <path d="M12 2.163c3.204 0 3.584.012 4.85.07 3.252.148 4.771 1.691 4.919 4.919.058 1.265.069 1.645.069 4.849 0 3.205-.012 3.584-.069 4.849-.149 3.225-1.664 4.771-4.919 4.919-1.266.058-1.644.07-4.85.07-3.204 0-3.584-.012-4.849-.07-3.26-.149-4.771-1.699-4.919-4.92-.058-1.265-.07-1.644-.07-4.849 0-3.204.013-3.583.07-4.849.149-3.227 1.664-4.771 4.919-4.919 1.266-.057 1.645-.069 4.849-.069zm0-2.163c-3.259 0-3.667.014-4.947.072-4.358.2-6.78 2.618-6.98 6.98-.059 1.281-.073 1.689-.073 4.948 0 3.259.014 3.668.072 4.948.2 4.358 2.618 6.78 6.98 6.98 1.281.058 1.689.072 4.948.072 3.259 0 3.668-.014 4.948-.072 4.354-.2 6.782-2.618 6.979-6.98.059-1.28.073-1.689.073-4.948 0-3.259-.014-3.667-.072-4.947-.196-4.354-2.617-6.78-6.979-6.98-1.281-.059-1.69-.073-4.949-.073zm0 5.838c-3.403 0-6.162 2.759-6.162 6.162s2.759 6.163 6.162 6.163 6.162-2.759 6.162-6.163c0-3.403-2.759-6.162-6.162-6.162zm0 10.162c-2.209 0-4-1.79-4-4 0-2.209 1.791-4 4-4s4 1.791 4 4c0 2.21-1.791 4-4 4zm6.406-11.845c-.796 0-1.441.645-1.441 1.44s.645 1.44 1.441 1.44c.795 0 1.439-.645 1.439-1.44s-.644-1.44-1.439-1.44z" />
    ),
  },
  {
    label: 'Facebook',
    href: 'https://www.facebook.com/share/184FAdjGpV/',
    icon: (
      <path d="M24 12.073c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.99 4.388 10.954 10.125 11.854v-8.385H7.078v-3.47h3.047V9.43c0-3.007 1.792-4.669 4.533-4.669 1.312 0 2.686.235 2.686.235v2.953H15.83c-1.491 0-1.956.925-1.956 1.874v2.25h3.328l-.532 3.47h-2.796v8.385C19.612 23.027 24 18.062 24 12.073z" />
    ),
  },
  {
    label: 'YouTube',
    href: 'https://youtube.com/@mohammadanandafulvi5058?si=iYPVlvu8crQAvej0',
    icon: (
      <path d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z" />
    ),
  },
];

const MODE_META = {
  login: { submit: 'Masuk' },
  register: { submit: 'Buat akun' },
  forgot: {
    title: 'Reset kata sandi',
    subtitle: 'Tautan dikirim ke email terhubung dengan username Anda.',
    submit: 'Kirim tautan',
  },
};

function SocialRow({ className, variant = 'light' }) {
  const btnClass =
    variant === 'light'
      ? 'border-cofind-paper/35 text-cofind-paper hover:border-cofind-paper hover:bg-cofind-paper/10'
      : 'border-cofind-rule text-cofind-muted hover:border-cofind-secondary hover:text-cofind-secondary';

  return (
    <div className={cn('flex flex-wrap gap-2.5', className)}>
      {SOCIAL_LINKS.map((item) => (
        <a
          key={item.label}
          href={item.href}
          target="_blank"
          rel="noopener noreferrer"
          className={cn(
            'flex h-10 w-10 items-center justify-center rounded-full border transition-colors',
            btnClass,
          )}
          aria-label={item.label}
        >
          <svg className="h-[1.125rem] w-[1.125rem]" fill="currentColor" viewBox="0 0 24 24" aria-hidden="true">
            {item.icon}
          </svg>
        </a>
      ))}
    </div>
  );
}

/** Kartu auth selalu mode terang agar kontras tetap di atas foto + dark mode global. */
const FORM_CARD_CLASS =
  'w-full max-w-md rounded-panel border border-stone-300 bg-white p-5 text-stone-900 shadow-cofind-md sm:p-7 dark:border-stone-300 dark:bg-white dark:text-stone-900';

const INPUT_GLASS_CLASS =
  '!border-stone-300 !bg-white !text-stone-900 placeholder:!text-stone-500 focus:!border-cofind-secondary dark:!border-stone-300 dark:!bg-white dark:!text-stone-900 dark:placeholder:!text-stone-500';

const TAB_TRACK_CLASS =
  'mb-6 grid grid-cols-2 gap-1.5 rounded-panel border border-stone-300 bg-stone-200 p-1.5 dark:border-stone-300 dark:bg-stone-200';

const TAB_ACTIVE_CLASS =
  'bg-white font-display text-base font-bold text-stone-900 shadow-cofind-sm ring-1 ring-stone-300 dark:bg-white dark:text-stone-900';

const TAB_INACTIVE_CLASS =
  'bg-transparent font-sans text-base font-semibold text-stone-900 hover:bg-white/70 dark:bg-transparent dark:text-stone-900 dark:hover:bg-white/70';

const BACK_HOME_ICON = (
  <svg className="h-4 w-4 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden>
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 19l-7-7m0 0l7-7m-7 7h18" />
  </svg>
);

/** Tombol keluar dari login tanpa masuk akun — tampil di atas (mobile) dan di bawah form. */
function BackToHomeButton({ className, variant = 'onDark' }) {
  const isCard = variant === 'inCard';
  return (
    <Link
      to="/"
      data-testid="login-back-home"
      className={cn(
        'inline-flex w-full items-center justify-center gap-2 rounded-control border text-base font-medium shadow-cofind-sm transition-colors min-h-[3rem] px-5 py-2.5',
        isCard
          ? 'border-stone-300 bg-stone-50 text-stone-900 hover:bg-white'
          : 'border-cofind-paper/40 bg-cofind-paper/10 text-cofind-paper hover:border-cofind-paper hover:bg-cofind-paper/20',
        className,
      )}
    >
      {BACK_HOME_ICON}
      Kembali ke beranda
    </Link>
  );
}

function TopNav({ className }) {
  return (
    <div className={cn('flex w-full flex-col items-stretch gap-4', className)}>
      <div className="flex w-full items-center justify-center">
        <Link to="/" className="font-display text-lg font-bold text-cofind-paper sm:text-xl">
          Cofind
        </Link>
      </div>
      <BackToHomeButton className="lg:hidden" variant="onDark" />
    </div>
  );
}

const Login = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { signIn, signUp, resetPassword, isAuthenticated, isAdmin, loading } = useAuth();

  const [mode, setMode] = useState('login');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [successLoginPopup, setSuccessLoginPopup] = useState(false);
  const [successLoginMessage, setSuccessLoginMessage] = useState('');

  const openLoginSuccessPopup = (loggedInUser) => {
    const adminLogin =
      loggedInUser?.is_admin === 1 ||
      loggedInUser?.is_admin === true ||
      loggedInUser?.role === 'admin' ||
      loggedInUser?.role === 'superadmin';
    setSuccessLoginMessage(adminLogin ? 'Login admin berhasil' : 'Login berhasil');
    setSuccessLoginPopup(true);
  };

  const switchMode = (next) => {
    setMode(next);
    setError('');
    setSuccess('');
  };

  useEffect(() => {
    document.title = 'Masuk - Cofind';
    return () => {
      document.title = 'Cofind';
    };
  }, []);

  useEffect(() => {
    if (isAuthenticated && !isSubmitting && !successLoginPopup) {
      if (isAdmin) {
        navigate('/admin', { replace: true });
        return;
      }

      const redirectState = location.state;
      let redirectPath = '/';
      let scrollToReview = false;
      let placeId = null;

      if (redirectState?.from?.pathname) {
        redirectPath = redirectState.from.pathname;
        scrollToReview = redirectState.scrollToReview || redirectState.from.search?.includes('scrollToReview');
        placeId = redirectState.placeId;
      } else if (redirectState?.from && typeof redirectState.from === 'string') {
        redirectPath = redirectState.from;
        scrollToReview = redirectState.scrollToReview;
        placeId = redirectState.placeId;
      } else if (redirectState?.placeId) {
        redirectPath = `/shop/${redirectState.placeId}`;
        scrollToReview = redirectState.scrollToReview || true;
        placeId = redirectState.placeId;
      }

      if (redirectPath && redirectPath !== '/') {
        navigate(redirectPath, {
          replace: true,
          state: { scrollToReview, placeId },
        });
      } else {
        navigate('/', { replace: true });
      }
    }
  }, [isAuthenticated, isAdmin, navigate, location, isSubmitting, successLoginPopup]);

  useEffect(() => {
    if (!successLoginPopup) return undefined;
    const timer = window.setTimeout(() => setSuccessLoginPopup(false), 2200);
    return () => window.clearTimeout(timer);
  }, [successLoginPopup]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    setIsSubmitting(true);

    try {
      if (mode === 'login') {
        if (!username.trim()) {
          setError('Username wajib diisi');
          setIsSubmitting(false);
          return;
        }

        const { data, error: signInError } = await signIn(username.trim(), password);
        if (signInError) {
          setError(signInError.message);
          setIsSubmitting(false);
        } else {
          openLoginSuccessPopup(data?.user);
        }
      } else if (mode === 'register') {
        if (!username.trim()) {
          setError('Username wajib diisi');
          setIsSubmitting(false);
          return;
        }
        if (username.trim().length < 3) {
          setError('Username minimal 3 karakter');
          setIsSubmitting(false);
          return;
        }
        if (password !== confirmPassword) {
          setError('Kata sandi tidak cocok');
          setIsSubmitting(false);
          return;
        }
        if (password.length < 8) {
          setError('Kata sandi minimal 8 karakter');
          setIsSubmitting(false);
          return;
        }

        const { error: signUpError } = await signUp(username.trim(), password, fullName.trim());

        if (signUpError) {
          setError(signUpError.message || 'Gagal mendaftar. Silakan coba lagi.');
        } else {
          const { data: loginData, error: loginError } = await signIn(username.trim(), password);
          if (loginError) {
            setSuccess('Registrasi berhasil. Silakan masuk dengan username Anda.');
            switchMode('login');
            setUsername('');
            setPassword('');
            setConfirmPassword('');
            setFullName('');
          } else {
            openLoginSuccessPopup(loginData?.user);
          }
        }
      } else if (mode === 'forgot') {
        if (!username.trim()) {
          setError('Username wajib diisi');
          setIsSubmitting(false);
          return;
        }

        const { error: resetError } = await resetPassword(username.trim());
        if (resetError) {
          setError(resetError.message);
        } else {
          setSuccess('Tautan reset telah dikirim. Periksa email Anda.');
        }
      }
    } catch {
      setError('Terjadi kesalahan. Silakan coba lagi.');
    } finally {
      setIsSubmitting(false);
    }
  };

  if (loading) {
    return <PageLoadingShell variant="login" />;
  }

  const meta = MODE_META[mode];

  const formPanel = (
    <div className="w-full">
      {mode !== 'forgot' ? (
        <div className={TAB_TRACK_CLASS} role="tablist" aria-label="Jenis akun">
          {[
            { id: 'login', label: 'Masuk' },
            { id: 'register', label: 'Daftar' },
          ].map((tab) => (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={mode === tab.id}
              data-testid={tab.id === 'register' ? 'login-switch-register' : undefined}
              onClick={() => switchMode(tab.id)}
              className={cn(
                'min-h-[2.875rem] rounded-control transition-colors',
                mode === tab.id ? TAB_ACTIVE_CLASS : TAB_INACTIVE_CLASS,
              )}
            >
              {tab.label}
            </button>
          ))}
        </div>
      ) : (
        <button
          type="button"
          onClick={() => switchMode('login')}
          className="mb-5 inline-flex items-center gap-1.5 text-sm font-semibold text-[#1f6b5c] hover:text-[#185a4d]"
        >
          <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden>
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 19l-7-7m0 0l7-7m-7 7h18" />
          </svg>
          Kembali
        </button>
      )}

      {mode === 'forgot' ? (
        <div className="mb-5">
          <h1 className="font-display text-2xl font-bold text-stone-900">{meta.title}</h1>
          <p className="mt-1.5 text-sm leading-relaxed text-stone-700">{meta.subtitle}</p>
        </div>
      ) : null}

      {error ? (
        <div
          data-testid="login-error"
          className="mb-4 rounded-control border border-red-200 bg-red-50 p-3"
          role="alert"
        >
          <p className="text-sm text-red-800">{error}</p>
        </div>
      ) : null}
      {success ? (
        <div
          data-testid="login-success"
          className="mb-4 rounded-control border border-emerald-200 bg-emerald-50 p-3"
          role="status"
        >
          <p className="text-sm text-emerald-900">{success}</p>
        </div>
      ) : null}

      <form data-testid="login-form" onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label htmlFor="login-username" className="mb-1.5 block text-sm font-semibold text-stone-900">
            Username
          </label>
          <Input
            id="login-username"
            data-testid="login-username"
            type="text"
            autoComplete="username"
            className={INPUT_GLASS_CLASS}
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder={mode === 'register' ? 'Min. 3 karakter' : 'Username Anda'}
            required
            minLength={mode === 'register' ? 3 : undefined}
          />
        </div>

        {mode === 'register' ? (
          <div>
            <label htmlFor="register-fullname" className="mb-1.5 block text-sm font-semibold text-stone-900">
              Nama lengkap <span className="font-normal text-stone-600">(opsional)</span>
            </label>
            <Input
              id="register-fullname"
              data-testid="register-fullname"
              type="text"
              autoComplete="name"
              className={INPUT_GLASS_CLASS}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Nama untuk profil"
            />
          </div>
        ) : null}

        {mode !== 'forgot' ? (
          <div>
            <div className="mb-1.5 flex items-center justify-between gap-2">
              <label htmlFor="login-password" className="text-sm font-semibold text-stone-900">
                Kata sandi
              </label>
              {mode === 'login' ? (
                <button
                  type="button"
                  onClick={() => switchMode('forgot')}
                  className="text-sm font-semibold text-[#5c3d2e] hover:text-[#4a3024]"
                >
                  Lupa kata sandi?
                </button>
              ) : null}
            </div>
            <Input
              id="login-password"
              data-testid="login-password"
              type="password"
              autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
              className={INPUT_GLASS_CLASS}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={mode === 'register' ? 'Min. 8 karakter' : 'Kata sandi Anda'}
              required
              minLength={mode === 'register' ? 8 : undefined}
            />
          </div>
        ) : null}

        {mode === 'register' ? (
          <div>
            <label htmlFor="register-confirm-password" className="mb-1.5 block text-sm font-semibold text-stone-900">
              Konfirmasi kata sandi
            </label>
            <Input
              id="register-confirm-password"
              data-testid="register-confirm-password"
              type="password"
              autoComplete="new-password"
              className={INPUT_GLASS_CLASS}
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="Ulangi kata sandi"
              required
              minLength={8}
            />
          </div>
        ) : null}

        <Button data-testid="login-submit" type="submit" disabled={isSubmitting} className="mt-1 w-full" size="lg">
          {isSubmitting ? (
            <>
              <span className="inline-block h-5 w-5 animate-spin rounded-full border-2 border-cofind-on-primary/30 border-t-cofind-on-primary" />
              <span>Memproses…</span>
            </>
          ) : (
            meta.submit
          )}
        </Button>
      </form>

      <BackToHomeButton className="mt-4" variant="inCard" />

      {mode === 'forgot' ? (
        <p className="mt-5 text-center text-sm text-stone-700">
          Ingat kata sandi?{' '}
          <button
            type="button"
            onClick={() => switchMode('login')}
            className="font-semibold text-[#5c3d2e] hover:text-[#4a3024] hover:underline"
          >
            Masuk
          </button>
        </p>
      ) : null}
    </div>
  );

  return (
    <div className="relative h-full min-h-0 w-full overflow-y-auto bg-cofind-ink">
      <div
        className="pointer-events-none fixed inset-0 bg-cofind-ink"
        style={{
          backgroundImage: `url(${coffeeshopBg})`,
          backgroundSize: 'cover',
          backgroundPosition: 'center',
        }}
        aria-hidden
      />
      <div
        className="pointer-events-none fixed inset-0 bg-gradient-to-br from-cofind-ink/88 via-cofind-ink/62 to-cofind-ink/78"
        aria-hidden
      />

      <div className="relative z-10 mx-auto flex min-h-full w-full max-w-[76rem] flex-col lg:min-h-0 lg:h-full lg:flex-row lg:items-stretch">
        <section
          className="hidden min-h-0 flex-1 flex-col justify-between px-8 py-10 lg:flex xl:px-14 xl:py-12"
          aria-label="Tentang Cofind"
        >
          <BackToHomeButton className="max-w-xs" variant="onDark" />
          <div className="max-w-md space-y-5 pt-6">
            <h1 className="font-display text-3xl font-bold leading-tight text-balance text-cofind-paper xl:text-4xl">
              Temukan coffee shop Pontianak yang pas untuk Anda
            </h1>
            <p className="text-base leading-relaxed text-cofind-paper/90">
              Rekomendasi dari ulasan asli, fasilitas, dan konteks kunjungan — bukan sekadar rating tinggi.
            </p>
          </div>
          <div className="pb-2">
            <p className="mb-3 text-sm text-cofind-paper/80">Ikuti tim Cofind</p>
            <SocialRow variant="light" />
          </div>
        </section>

        <section className="flex min-h-0 w-full flex-1 flex-col lg:max-w-xl lg:flex-none lg:justify-center xl:max-w-[28rem]">
          <div className="flex flex-1 flex-col items-center justify-center px-4 pb-8 pt-4 sm:px-6 sm:pt-6 lg:px-8 lg:pb-10 lg:pt-10">
            <TopNav className="mb-6 w-full max-w-md" />

            <div className={FORM_CARD_CLASS}>{formPanel}</div>

            <div className="mt-6 w-full max-w-md lg:hidden">
              <SocialRow variant="light" className="justify-center" />
            </div>
          </div>
        </section>
      </div>

      {successLoginPopup ? (
        <div
          className="fixed inset-0 z-[200] flex items-center justify-center p-4 sm:p-6"
          role="alertdialog"
          aria-modal="true"
          aria-labelledby="login-success-popup-title"
          aria-describedby="login-success-popup-desc"
        >
          <div
            className="absolute inset-0 bg-cofind-ink/60"
            aria-hidden="true"
            onClick={() => setSuccessLoginPopup(false)}
          />
          <div className="relative z-10 w-full max-w-sm rounded-panel border border-stone-300 bg-white p-6 text-center text-stone-900 shadow-cofind-md dark:border-stone-300 dark:bg-white dark:text-stone-900">
            <div
              className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-emerald-600 text-white"
              aria-hidden
            >
              <svg className="h-6 w-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
              </svg>
            </div>
            <h3 id="login-success-popup-title" className="font-display text-lg font-bold text-stone-900">
              {successLoginMessage}
            </h3>
            <p id="login-success-popup-desc" className="mt-2 text-sm font-medium text-stone-700">
              Mengarahkan ke halaman berikutnya…
            </p>
            <Button type="button" className="mt-5 w-full" size="md" onClick={() => setSuccessLoginPopup(false)}>
              OK
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
};

export default Login;