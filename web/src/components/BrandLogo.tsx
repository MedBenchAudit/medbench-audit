interface BrandLogoProps {
  compact?: boolean;
  onDarkHero?: boolean;
}

export default function BrandLogo({ compact = false, onDarkHero = false }: BrandLogoProps) {
  return (
    <span data-testid="brand-logo" className="inline-flex items-center gap-2.5">
      <svg
        width={compact ? 28 : 34}
        height={compact ? 28 : 34}
        viewBox="0 0 36 36"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
        className="shrink-0"
      >
        {/* Outer precision hexagonal diagnostic prism */}
        <path
          d="M18 2.2L31.7 10.1V25.9L18 33.8L4.3 25.9V10.1L18 2.2Z"
          fill="#07131B"
          stroke={onDarkHero ? '#2EE6C5' : '#0A8A7E'}
          strokeWidth="1.6"
        />
        {/* Internal 6-axis calibration faceted chords */}
        <path
          d="M18 2.2V11.2M31.7 10.1L23.9 14.6M31.7 25.9L23.9 21.4M18 33.8V24.8M4.3 25.9L12.1 21.4M4.3 10.1L12.1 14.6"
          stroke="#2EE6C5"
          strokeOpacity="0.48"
          strokeWidth="1.2"
          strokeLinecap="round"
        />
        {/* Inner optical reticle hexagon */}
        <path
          d="M18 9.2L25.6 13.6V22.4L18 26.8L10.4 22.4V13.6L18 9.2Z"
          fill="#0D9488"
          fillOpacity="0.22"
          stroke="#2EE6C5"
          strokeWidth="1.35"
        />
        {/* Sculpted clinical cross aperture */}
        <path
          d="M18 13.1V22.9M13.1 18H22.9"
          stroke="#F8FAFC"
          strokeWidth="2.1"
          strokeLinecap="round"
        />
        {/* Focal verification core */}
        <circle cx="18" cy="18" r="2.1" fill="#2EE6C5" />
      </svg>

      <span className="flex flex-col leading-none">
        <span
          className={`font-display font-extrabold tracking-[-0.03em] ${
            compact ? 'text-[15px]' : 'text-[17px]'
          } ${onDarkHero ? 'text-white' : 'text-[#08131A] dark:text-white'}`}
        >
          MedBench{' '}
          <span className={onDarkHero ? 'text-[#2EE6C5]' : 'text-[#0A8A7E] dark:text-[#2EE6C5]'}>
            Audit
          </span>
        </span>
      </span>
    </span>
  );
}
