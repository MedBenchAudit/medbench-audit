import { useEffect, useState } from 'react';
import { Menu, Moon, Search, Sun, X } from 'lucide-react';
import { useTheme } from '../lib/theme';
import BrandLogo from './BrandLogo';
import { OPEN_CMDK_EVENT } from './CommandPalette';

interface NavbarProps {
  currentPath: string;
}

const LINKS = [
  { href: '/', label: 'Home' },
  { href: '/observatory/', label: 'Observatory' },
  { href: '/compare/', label: 'Compare' },
  { href: '/decide/', label: 'Decide' },
  { href: '/atlas/', label: 'Atlas' },
  { href: '/data/', label: 'Data & API' },
  { href: '/workbench/', label: 'Workbench' },
  { href: '/methodology/', label: 'Methodology' },
];

export default function Navbar({ currentPath }: NavbarProps) {
  const [open, setOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const { isDark, toggleTheme } = useTheme();

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 28);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  const isActive = (href: string) => {
    if (href === '/') return currentPath === '/' || currentPath === '';
    return currentPath.startsWith(href);
  };

  const openSearch = () => {
    setOpen(false);
    window.dispatchEvent(new CustomEvent(OPEN_CMDK_EVENT));
  };

  return (
    <header
      className={`sticky top-0 z-40 border-b backdrop-blur-md transition-colors duration-200 ${
        scrolled
          ? 'border-[#DCE5E6]/95 bg-white/92 dark:border-slate-800/90 dark:bg-[#060C12]/92'
          : 'border-transparent bg-[#F5F8F8]/82 dark:bg-[#060C12]/82'
      }`}
    >
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-2.5 max-[360px]:gap-1.5 max-[360px]:px-2.5">
        <a href="/" className="min-w-0 shrink truncate no-underline max-[360px]:text-sm">
          <BrandLogo />
        </a>

        <nav
          className="surface-inset hidden items-center gap-0.5 rounded-xl p-1 transition-colors lg:flex"
          aria-label="Primary navigation"
        >
          {LINKS.map((link) => {
            const active = isActive(link.href);
            return (
              <a
                key={link.href}
                href={link.href}
                className={`tactile relative rounded-lg px-3 py-1.5 text-[13px] font-medium ${
                  active
                    ? 'bg-white text-[#08131A] shadow-xs dark:bg-[#132230] dark:text-white'
                    : 'text-[#3D515C] hover:text-[#08131A] dark:text-slate-400 dark:hover:text-white'
                }`}
              >
                {link.label}
              </a>
            );
          })}
        </nav>

        <div className="flex shrink-0 items-center gap-2 max-[360px]:gap-1">
          <button
            type="button"
            data-testid="cmdk-trigger"
            onClick={openSearch}
            aria-label="Open command search (Cmd+K)"
            className="tactile inline-flex h-11 w-11 items-center justify-center gap-2 rounded-lg border border-[#DCE5E6] bg-white/95 text-[13px] text-[#5A6F7B] hover:border-[#B8C8CA] hover:text-[#08131A] max-[360px]:h-9 max-[360px]:w-9 sm:h-9 sm:w-auto sm:px-2.5 dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-300 dark:hover:border-[#2EE6C5]/40 dark:hover:text-white"
          >
            <Search className="h-3.5 w-3.5 shrink-0" />
            <span className="hidden sm:inline">Search…</span>
            <kbd className="hidden rounded border border-[#DCE5E6] bg-[#F5F8F8] px-1.5 py-0.5 font-sans text-[11px] font-semibold text-[#3D515C] sm:inline-block dark:border-white/15 dark:bg-[#060C12] dark:text-slate-300">
              ⌘K
            </kbd>
          </button>

          <button
            type="button"
            data-testid="theme-toggle"
            onClick={toggleTheme}
            aria-label={isDark ? 'Switch to light theme' : 'Switch to dark theme'}
            title={isDark ? 'Switch to light theme' : 'Switch to dark theme'}
            className="tactile inline-flex h-11 w-11 items-center justify-center rounded-lg border border-[#DCE5E6] bg-white text-[#3D515C] hover:border-[#B8C8CA] hover:bg-[#F5F8F8] max-[360px]:h-9 max-[360px]:w-9 sm:h-9 sm:w-9 dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-200 dark:hover:border-[#2EE6C5]/40 dark:hover:bg-[#132230]"
          >
            {isDark ? <Sun className="h-4 w-4 text-amber-300" /> : <Moon className="h-4 w-4" />}
          </button>

          <button
            type="button"
            onClick={() => setOpen((prev) => !prev)}
            className="tactile inline-flex h-11 w-11 items-center justify-center rounded-lg border border-[#DCE5E6] bg-white text-[#08131A] max-[360px]:h-9 max-[360px]:w-9 sm:h-9 sm:w-9 lg:hidden dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-100"
            aria-label={open ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={open}
          >
            {open ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {open && (
        <nav
          className="border-t border-[#DCE5E6] bg-white/95 px-4 py-2.5 backdrop-blur-md lg:hidden dark:border-slate-800 dark:bg-[#060C12]/95"
          aria-label="Mobile navigation"
        >
          <div className="flex flex-col gap-1">
            {LINKS.map((link) => (
              <a
                key={link.href}
                href={link.href}
                onClick={() => setOpen(false)}
                className={`rounded-lg px-3 py-2 text-sm font-medium ${
                  isActive(link.href)
                    ? 'bg-[#E6F7F5] text-[#0A8A7E] dark:bg-teal-950/60 dark:text-[#2EE6C5]'
                    : 'text-[#3D515C] hover:bg-[#F5F8F8] dark:text-slate-300 dark:hover:bg-slate-900'
                }`}
              >
                {link.label}
              </a>
            ))}
          </div>
        </nav>
      )}
    </header>
  );
}
