import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import {
  ArrowRight,
  Bath,
  BedDouble,
  Box,
  Camera,
  Check,
  CheckCircle2,
  CircleAlert,
  Download,
  FileImage,
  FileText,
  Gift,
  Layers,
  Link2,
  Lock,
  Menu,
  Armchair,
  Plus,
  Ruler,
  Smartphone,
  ChevronsLeftRight,
  ShieldCheck,
  CopyPlus,
  Sofa,
  Sparkles,
  Table2,
  Leaf,
  CookingPot,
  Refrigerator,
  DoorClosed,
  X,
} from "lucide-react";
import { ROOMS } from "./lib/data";
import { analyze } from "./lib/geometry";
import type { RoomTemplate } from "./lib/types";
import DemoEditor from "./components/DemoEditor";
import PlanPreview from "./components/PlanPreview";
import Modal from "./components/Modal";
import GuideCards from "./components/GuideCards";
import BlueprintCanvas, { scrollFraction } from "./components/BlueprintCanvas";
import LiveCanvas from "./components/LiveCanvas";
import BlueprintSvg from "./components/BlueprintSvg";
import useLandingMotion from "./hooks/useLandingMotion";
import { HERO_PLAN, STUDIO_PLAN } from "./three/plans";
import { planFromTemplate, type PlanRoom } from "./three/plan";
import type { ModelScene } from "./three/model-scene";
import type { PhotoScene } from "./three/photo-scene";
import type { BlueprintScene } from "./three/blueprint-scene";

const navigation = [
  ["why", "Возможности"],
  ["how", "Как это работает"],
  ["library", "3D-каталог"],
  ["templates", "Примеры"],
  ["faq", "FAQ"],
];

const faq = [
  [
    "Нужно ли устанавливать программу?",
    "Нет. RoomFit работает прямо в браузере на компьютере и телефоне. Демо на этой странице открывается без регистрации и сохраняет план на устройстве.",
  ],
  [
    "Это бесплатно?",
    "Да. Текущая версия платформы бесплатна: создай аккаунт, нарисуй комнату, расставь мебель и сохраняй проекты в облаке.",
  ],
  [
    "Насколько точные размеры?",
    "Комната и мебель задаются в сантиметрах и отображаются в одном масштабе в 2D и 3D. RoomFit проверяет пересечения, проходы и зону открывания дверей. Перед покупкой сверься с реальными замерами.",
  ],
  [
    "Можно ли загрузить план квартиры?",
    "Да. Загрузи PNG, JPG или PDF как подложку, откалибруй масштаб по известному расстоянию и обведи стены, двери и окна.",
  ],
  [
    "Есть ли 3D?",
    "Да. Любой проект переключается в 3D: объёмные стены с настоящими проёмами, мебель из студийной библиотеки, материалы и вращение камеры. Изменения общие для 2D и 3D; перемещать мебель пока удобнее в 2D.",
  ],
  [
    "Как добавить свою мебель?",
    "Задай размеры предмета вручную или создай личную 3D-модель по 1–4 фото: укажи реальные габариты, проверь результат и добавь модель в свой каталог. Личные модели видишь только ты.",
  ],
  [
    "Можно ли пользоваться с телефона?",
    "Да. Лендинг, демо и платформа адаптированы для телефона: предметы перемещаются пальцем, размеры редактируются в панели свойств.",
  ],
];

function Logo() {
  return (
    <span className="logo">
      <img src="/assets/logo-mark-dark.png" width={38} height={38} alt="" />
      <span>
        Room<span>Fit</span>
      </span>
    </span>
  );
}
const platformUrl = (
  import.meta.env.VITE_PLATFORM_URL ||
  (import.meta.env.PROD ? "https://platform.roomfit.art" : "http://127.0.0.1:4181")
)
  .trim()
  .replace(/\/$/, "");

function StartLink({
  children = "Начать бесплатно",
  className = "",
  href = `${platformUrl}/register`,
}: {
  children?: ReactNode;
  className?: string;
  href?: string;
}) {
  return (
    <a className={`button button-gold ${className}`} href={href}>
      {children}
      <ArrowRight size={18} />
    </a>
  );
}

function Heading({ title, accent, children, center }: { title: string; accent?: string; children?: ReactNode; center?: boolean }) {
  return (
    <div className={`lp-heading ${center ? "center" : ""}`}>
      <h2>
        {title} {accent && <span className="gold">{accent}</span>}
      </h2>
      {children && <p>{children}</p>}
    </div>
  );
}

/** Runs `fn` with the scroll fraction (0..1) of a tall pinned section. */
function useScrollFraction(ref: React.RefObject<HTMLElement | null>, fn: (f: number) => void) {
  const fnRef = useRef(fn);
  fnRef.current = fn;
  useEffect(() => {
    let raf = 0;
    const update = () => {
      raf = 0;
      if (ref.current) fnRef.current(scrollFraction(ref.current));
    };
    const on = () => {
      if (!raf) raf = requestAnimationFrame(update);
    };
    update();
    window.addEventListener("scroll", on, { passive: true });
    window.addEventListener("resize", on);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("scroll", on);
      window.removeEventListener("resize", on);
    };
  }, [ref]);
}

/** Pre-rendered 3D image (see scripts/render-stills.mjs); the live page renders no extra WebGL for it. */
function Still({ id, alt = "", className = "", eager = false }: { id: string; alt?: string; className?: string; eager?: boolean }) {
  return <img className={className} src={`/stills/${id}.webp`} alt={alt} loading={eager ? "eager" : "lazy"} decoding="async" />;
}

/* ================================================================ sections */

function Hero() {
  const pin = useRef<HTMLElement>(null);
  const bar = useRef<HTMLSpanElement>(null);
  const [scene, setScene] = useState<BlueprintScene | null>(null);
  // stacked (phones, portrait tablets), compact (small landscape screens) or wide framing of the room
  const [tier, setTier] = useState<"stacked" | "compact" | "wide">("wide");
  useEffect(() => {
    if (window.matchMedia("(max-width: 760px), (max-width: 1100px) and (orientation: portrait)").matches) setTier("stacked");
    else if (window.innerWidth < 1240 || window.innerWidth / window.innerHeight < 1.45) setTier("compact");
  }, []);
  useEffect(() => {
    if (!scene) return;
    // runs only while the scene itself is rendering — no idle frame loop
    let last = -1;
    const off = scene.stage.onFrame(() => {
      const p = Math.round(scene.progress * 200) / 200;
      if (p !== last) bar.current?.style.setProperty("--p", String((last = p)));
      return false;
    });
    return () => {
      off();
    };
  }, [scene]);
  const drive = useMemo(() => ({ kind: "intro-scroll" as const, introTo: 0.52, scrollRef: pin, seconds: 3.8 }), []);
  return (
    <section id="top" ref={pin} className="lp-hero section-dark">
      <div className="lp-hero-sticky">
        <BlueprintCanvas
          className="lp-hero-scene"
          plan={HERO_PLAN}
          drive={drive}
          from={{ polar: 30, azimuth: 14, zoom: tier === "compact" ? 0.66 : 0.8 }}
          to={{ polar: 55, azimuth: 38, zoom: tier === "compact" ? 0.68 : 0.8 }}
          fixedView
          priority
          shiftX={tier === "stacked" ? 0 : tier === "compact" ? 0.27 : 0.21}
          shiftY={tier === "stacked" ? 0.17 : 0}
          label="Чертёж гостиной превращается в 3D-комнату с мебелью"
          onScene={setScene}
        />
        <div className="container lp-hero-grid">
          <div className="lp-hero-copy" data-reveal="hero">
            <h1>
              Нарисуй план, расставь мебель — увидь комнату <span className="gold">в&nbsp;3D</span>
            </h1>
            <p>
              Точный чертёж в 2D, 170+ студийных 3D-моделей мебели и техники и проверка, что всё поместится — ещё до покупки.
            </p>
            <div className="lp-actions">
              <StartLink className="button-lg" />
              <a className="button button-ghost" href="#how">
                Как это работает
              </a>
            </div>
          </div>
        </div>
        <div className="container lp-hero-foot">
          <div className="lp-hero-strip">
            <div>
              <b>
                <Box size={16} /> Материалы
              </b>
              <small>песок · графит · орех</small>
              <span className="swatches">
                <i style={{ background: "#c8b9a2" }} />
                <i style={{ background: "#3b3b3d" }} />
                <i style={{ background: "#6b4a33" }} />
              </span>
            </div>
            <div>
              <b>
                <Camera size={16} /> Своя мебель в 3D
              </b>
              <small>из 1–4 фото</small>
            </div>
            <div>
              <b>
                <Ruler size={16} /> Реальные размеры
              </b>
              <small>в сантиметрах</small>
            </div>
          </div>
          <span className="lp-hero-progress" ref={bar} aria-hidden="true">
            <small>2D</small>
            <span>
              <i />
            </span>
            <small>3D</small>
          </span>
        </div>
      </div>
    </section>
  );
}

function Why() {
  return (
    <section id="why" className="lp-section section-dark lp-why">
      <div className="container">
        <div className="lp-why-top">
          <div className="lp-why-intro" data-reveal="hero">
            <h2>
              Почему <span className="gold">RoomFit</span>
            </h2>
            <p>Покупай мебель, зная, что она встанет.</p>
            <StartLink className="button-lg" />
          </div>
          <PlanCompare />
        </div>
        <div className="lp-cards">
          <article className="lp-card" data-reveal="card">
            <h3>
              <Box className="lp-card-icon" size={30} strokeWidth={1.5} />
              Реальные размеры
            </h3>
            <div className="lp-card-art art-tape">
              <Still id="why-tape" alt="" />
              <svg className="art-dim" viewBox="0 0 220 60" aria-hidden="true">
                <path d="M8 50 L212 14" />
                <path d="M8 50 l10 -9 M8 50 l13 3 M212 14 l-13 -3 M212 14 l-10 9" />
              </svg>
              <span className="art-label">200 см</span>
            </div>
          </article>
          <article className="lp-card" data-reveal="card">
            <h3>
              <Layers className="lp-card-icon" size={30} strokeWidth={1.5} />
              План и 3D в&nbsp;одном месте
            </h3>
            <div className="lp-card-art art-plan3d">
              <div className="art-sheet">
                <BlueprintSvg plan={WHY_PLAN} tilt={false} />
              </div>
              <svg className="art-arrow" viewBox="0 0 120 60" aria-hidden="true">
                <path d="M6 52 C 30 6, 80 4, 110 30" />
                <path d="M110 30 l-12 -2 M110 30 l-3 -12" />
              </svg>
              <Still id="why-plan3d" className="art-room" alt="" />
            </div>
          </article>
          <article className="lp-card" data-reveal="card">
            <h3>
              <ShieldCheck className="lp-card-icon" size={30} strokeWidth={1.5} />
              Проверка столкновений и&nbsp;проходов
            </h3>
            <div className="lp-card-art art-clearance">
              <Still id="why-clearance" alt="" />
              <span className="art-label ok">70 см</span>
            </div>
          </article>
          <article className="lp-card" data-reveal="card">
            <h3>
              <CopyPlus className="lp-card-icon" size={30} strokeWidth={1.5} />
              Варианты и&nbsp;сравнение
            </h3>
            <div className="lp-card-art art-ab">
              <figure className="ab-a">
                <Still id="why-a" alt="" />
                <b>A</b>
              </figure>
              <figure className="ab-b">
                <Still id="why-b" alt="" />
                <b>B</b>
              </figure>
            </div>
          </article>
        </div>
        <div className="lp-trust">
          <span>
            <Gift size={26} strokeWidth={1.5} /> Бесплатно
          </span>
          <span>
            <Download size={26} strokeWidth={1.5} /> Без установки
          </span>
          <span>
            <Smartphone size={26} strokeWidth={1.5} /> Работает на телефоне
          </span>
        </div>
      </div>
    </section>
  );
}

/** Drag the gold scan line: the same room as a blueprint (left) and in 3D (right). */
function PlanCompare() {
  const box = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState(100);
  const [auto, setAuto] = useState(true);
  const dragging = useRef(false);
  useEffect(() => {
    const el = box.current!;
    const io = new IntersectionObserver(
      ([e]) => {
        if (e.intersectionRatio < 0.45) return;
        io.disconnect();
        // one gentle sweep that reveals most of the 3D room
        requestAnimationFrame(() => setPos(38));
      },
      { threshold: [0, 0.45] },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);
  const fromPointer = (clientX: number) => {
    const r = box.current!.getBoundingClientRect();
    setPos(Math.min(100, Math.max(0, ((clientX - r.left) / r.width) * 100)));
  };
  return (
    <figure
      ref={box}
      className={`lp-compare ${auto ? "auto" : ""}`}
      data-reveal="card"
      onPointerDown={(e) => {
        dragging.current = true;
        setAuto(false);
        e.currentTarget.setPointerCapture(e.pointerId);
        fromPointer(e.clientX);
      }}
      onPointerMove={(e) => dragging.current && fromPointer(e.clientX)}
      onPointerUp={() => (dragging.current = false)}
      style={{ ["--pos" as string]: `${pos}%` }}
    >
      <Still id="why-room-2d" className="cmp-2d" alt="Чертёж гостиной 400 × 480 см" />
      <Still id="why-room-3d" className="cmp-3d" alt="Та же гостиная в 3D" />
      <span className="cmp-tag cmp-tag-2d">Чертёж</span>
      <span className="cmp-tag cmp-tag-3d">3D</span>
      <span
        className="cmp-handle"
        role="slider"
        tabIndex={0}
        aria-label="Сравнить чертёж и 3D"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(pos)}
        onKeyDown={(e) => {
          if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
          e.preventDefault();
          setAuto(false);
          setPos((p) => Math.min(100, Math.max(0, p + (e.key === "ArrowLeft" ? -5 : 5))));
        }}
      >
        <i>
          <ChevronsLeftRight size={18} />
        </i>
      </span>
    </figure>
  );
}

const WHY_PLAN: PlanRoom = { ...planFromTemplate(ROOMS.living), dimensions: false };

const HOW_STEPS = [
  ["Нарисуй комнату", "Задай размеры стен — прямоугольная, Г-образная или своя форма."],
  ["Добавь двери, окна и мебель", "Выбери из 170+ студийных моделей и задай материалы."],
  ["Переключись в 3D", "Та же комната — объёмно и в реальном масштабе."],
  ["Проверь и сохрани", "Проверка столкновений и проходов, экспорт PNG/PDF и ссылка."],
];

function How() {
  const pin = useRef<HTMLElement>(null);
  const [step, setStep] = useState(0);
  const steps = useRef<HTMLOListElement>(null);
  useScrollFraction(pin, (v) => {
    // the progress line is a CSS variable; React only re-renders when the step changes
    steps.current?.style.setProperty("--f", v.toFixed(3));
    setStep(v < 0.2 ? 0 : v < 0.45 ? 1 : v < 0.8 ? 2 : 3);
  });
  const plan = useMemo(() => planFromTemplate(ROOMS.bedroom), []);
  const drive = useMemo(() => ({ kind: "scroll" as const, scrollRef: pin }), []);
  return (
    <section id="how" ref={pin} className="lp-how section-dark">
      <div className="lp-how-sticky">
        <div className="container lp-how-grid">
          <div className="lp-how-copy">
            <Heading title="Как это" accent="работает">
              От плана в реальных размерах до готового 3D — в четыре шага.
            </Heading>
            <ol className="lp-steps" ref={steps}>
              {HOW_STEPS.map(([title, text], i) => (
                <li key={title} className={i === step ? "active" : i < step ? "done" : ""}>
                  <span className="num">{i + 1}</span>
                  <div>
                    <h3>{title}</h3>
                    <p>{text}</p>
                  </div>
                </li>
              ))}
            </ol>
            <StartLink />
          </div>
          <div className="lp-how-visual">
            <BlueprintCanvas
              plan={plan}
              drive={drive}
              from={{ polar: 4, azimuth: 0, zoom: 1.05 }}
              to={{ polar: 55, azimuth: -34, zoom: 0.9 }}
              revealSpan={[0.38, 0.74]}
              drawSpeed={1.05}
              label="Спальня 12 м²: чертёж, мебель и 3D"
            />
            <div className={`how-badges ${step === 3 ? "on" : ""}`}>
              <span className="ok">
                <CheckCircle2 size={17} /> Всё поместится
              </span>
              <span>
                <FileImage size={16} /> PNG
              </span>
              <span>
                <FileText size={16} /> PDF
              </span>
              <span>
                <Link2 size={16} /> Ссылка
              </span>
            </div>
            <div className={`how-toggle ${step >= 2 ? "is-3d" : ""}`} aria-hidden="true">
              <span>2D</span>
              <span>3D</span>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

const LIBRARY = [
  ["sofa", "Диваны", Sofa],
  ["bed-double", "Кровати", BedDouble],
  ["armchair", "Кресла", Armchair],
  ["table", "Столы", Table2],
  ["wardrobe", "Шкафы", DoorClosed],
  ["kitchen", "Кухня", CookingPot],
  ["bath", "Ванная", Bath],
  ["fridge", "Техника", Refrigerator],
  ["plant", "Декор", Leaf],
] as const;

function Library() {
  const [scene, setScene] = useState<ModelScene | null>(null);
  const [model, setModel] = useState<string>("sofa");
  const [variant, setVariant] = useState("original");
  const [info, setInfo] = useState<{ width_mm: number; depth_mm: number; height_mm: number; top?: string; material_variants?: { id: string; name: string; color: string }[] }>();
  const [all, setAll] = useState<[string, { top?: string }][]>([]);
  useEffect(() => {
    if (!scene) return;
    scene.setModel(model, variant);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scene, model]);
  useEffect(() => {
    scene?.setVariant(variant);
  }, [scene, variant]);
  useEffect(() => {
    import("./three/engine")
      .then((e) => e.loadManifest())
      .then((m) => {
        const furniture = Object.entries(m).filter(([, v]) => v.material_variants?.length);
        setAll(furniture);
        setInfo(m[model]);
      })
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const choose = (id: string) => {
    setModel(id);
    setVariant("original");
    import("./three/engine").then((e) => e.loadManifest()).then((m) => setInfo(m[id])).catch(() => {});
  };
  const variants = info?.material_variants ?? [
    { id: "original", name: "Оригинал", color: "#b3ada6" },
    { id: "sand", name: "Песочный", color: "#c8b9a2" },
    { id: "graphite", name: "Графит", color: "#3b3b3d" },
    { id: "walnut", name: "Орех", color: "#6b4a33" },
  ];
  return (
    <section id="library" className="lp-section section-dark lp-library">
      <div className="container">
        <div className="lp-library-grid">
          <div className="lp-library-copy">
            <Heading title="3D-библиотека:" accent="170+ студийных моделей">
              Мебель и техника с реальными размерами, вариантами отделки и согласованным видом сверху для плана.
            </Heading>
            <div className="lp-cats" role="tablist" aria-label="Категории мебели">
              {LIBRARY.map(([id, name, Icon]) => (
                <button key={id} role="tab" aria-selected={model === id} className={model === id ? "on" : ""} onClick={() => choose(id)}>
                  <Icon size={16} /> {name}
                </button>
              ))}
            </div>
            <div className="lp-materials">
              <small>Материал</small>
              <div>
                {variants.map((v) => (
                  <button
                    key={v.id}
                    className={variant === v.id ? "on" : ""}
                    onClick={() => setVariant(v.id)}
                    aria-pressed={variant === v.id}
                    aria-label={`Материал: ${v.name}`}
                  >
                    <i style={{ background: v.color }} />
                    <span>{v.name}</span>
                  </button>
                ))}
              </div>
            </div>
            {info && (
              <div className="lp-spec">
                <span>
                  <Ruler size={16} /> {Math.round(info.width_mm / 10)} × {Math.round(info.depth_mm / 10)} × {Math.round(info.height_mm / 10)} см
                </span>
                {info.top && (
                  <span className="lp-top">
                    <img src={info.top.startsWith("/") ? info.top : `/models/${info.top}`} alt="" width={64} height={40} />
                    вид сверху для 2D
                  </span>
                )}
              </div>
            )}
            <StartLink href={`${platformUrl}/furniture`}>Открыть каталог</StartLink>
          </div>
          <LiveCanvas<ModelScene>
            className="lp-showroom"
            label="Модель мебели из библиотеки на вращающейся подставке"
            onScene={setScene}
            fallback={info?.top ? <img className="live-fallback" src={info.top} alt="" /> : undefined}
            create={async (canvas, overlay) => {
              const { ModelScene } = await import("./three/model-scene");
              return new ModelScene({ canvas, overlay, orbit: true, autoRotate: 0.22, elevation: 22, fit: 1.75 });
            }}
          >
            <span className="drag-hint">
              <Box size={15} /> Покрути модель
            </span>
          </LiveCanvas>
        </div>
        {all.length > 0 && (
          <div className="lp-shelf" aria-label="Все модели">
            {all.map(([id, v]) => (
              <button key={id} className={model === id ? "on" : ""} onClick={() => choose(id)} aria-label={id}>
                {v.top && <img src={v.top.startsWith("/") ? v.top : `/models/${v.top}`} alt="" loading="lazy" />}
              </button>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}

const PHOTO_STEPS = [
  ["Загрузи 1–4 фото", "Сфотографируй свою мебель с разных сторон."],
  ["Укажи размеры", "Ширина, глубина и высота — модель будет точной."],
  ["Создаём 3D-модель", "Реконструкция, проверка и согласованный вид сверху."],
  ["Готово — в твоём каталоге", "Ставь модель в план и смотри в 3D."],
];

function Photo() {
  const pin = useRef<HTMLElement>(null);
  const sceneRef = useRef<PhotoScene | null>(null);
  const [step, setStep] = useState(0);
  const ring = useRef<HTMLDivElement>(null);
  const pctText = useRef<HTMLElement>(null);
  useScrollFraction(pin, (v) => {
    sceneRef.current?.setProgress(v);
    setStep(v < 0.2 ? 0 : v < 0.4 ? 1 : v < 0.72 ? 2 : 3);
    const pct = Math.round(Math.min(1, Math.max(0, (v - 0.38) / 0.3)) * 100);
    ring.current?.style.setProperty("--pct", String(pct));
    if (pctText.current) pctText.current.textContent = `${pct}%`;
  });
  return (
    <section id="photo" ref={pin} className="lp-photo section-dark">
      <div className="lp-photo-sticky">
        <div className="container lp-photo-grid">
          <div className="lp-photo-copy">
            <Heading title="Своя мебель —" accent="в 3D по фото">
              Загрузи фото своей мебели, укажи реальные размеры — RoomFit создаст 3D-модель для твоих планировок.
            </Heading>
            <ol className="lp-steps compact">
              {PHOTO_STEPS.map(([title, text], i) => (
                <li key={title} className={i === step ? "active" : i < step ? "done" : ""}>
                  <span className="num">{i + 1}</span>
                  <div>
                    <h3>{title}</h3>
                    <p>{text}</p>
                  </div>
                </li>
              ))}
            </ol>
            <div className="lp-photo-actions">
              <StartLink>Создать 3D по фото</StartLink>
              <span className="lp-note">
                <Lock size={15} /> Модели приватные — видишь только ты
              </span>
            </div>
          </div>
          <div className="lp-photo-visual">
            <LiveCanvas<PhotoScene>
              className="lp-photo-scene"
              label="Фото кресла превращается в 3D-модель"
              fallback={<img className="live-fallback photo" src="/textures/armchair-photo.webp" alt="" />}
              create={async (canvas) => {
                const { PhotoScene } = await import("./three/photo-scene");
                const s = new PhotoScene(canvas);
                if (pin.current) s.setProgress(scrollFraction(pin.current), true);
                return s;
              }}
              onScene={(s) => (sceneRef.current = s)}
            />
            <div className={`photo-dims ${step === 1 ? "on" : ""}`}>
              <b>Реальные размеры</b>
              <span>
                Ширина <i>82 см</i>
              </span>
              <span>
                Глубина <i>85 см</i>
              </span>
              <span>
                Высота <i>78 см</i>
              </span>
            </div>
            <div className={`photo-ring ${step === 2 ? "on" : ""}`} ref={ring}>
              <b ref={pctText}>0%</b>
              <small>Создаём модель…</small>
            </div>
            <span className={`photo-done ${step === 3 ? "on" : ""}`}>
              <CheckCircle2 size={16} /> В моём каталоге
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}

function freeArea(t: RoomTemplate) {
  const used = t.items.filter((i) => i.type !== "rug").reduce((s, i) => s + i.w * i.h, 0);
  return Math.round((1 - used / (t.room.w * t.room.h)) * 100);
}

function Check3D() {
  const [variant, setVariant] = useState<"a" | "b">("a");
  const bad = ROOMS.bedroomB,
    good = ROOMS.bedroom;
  const statusBad = analyze(bad.room, bad.items, bad.doors);
  const statusGood = analyze(good.room, good.items, good.doors);
  const firstIssue = statusBad.issues[0]?.text ?? "Кресло мешает открыть дверь";
  return (
    <section id="check" className="lp-section section-dark lp-check">
      <div className="container">
        <div className="lp-check-head">
          <Heading title="Проверка и" accent="варианты">
            RoomFit проверяет столкновения и ширину проходов, предлагает варианты расстановки и помогает выбрать лучший.
          </Heading>
          <div className="lp-check-chips">
            <span>
              <Box size={16} /> Что сюда поместится?
            </span>
            <span>
              <Sparkles size={16} /> Умная расстановка — 3 предложения
            </span>
          </div>
        </div>
        <div className="lp-check-grid">
          <div className="lp-fix" data-reveal="card">
            <div className="lp-fix-plan bad">
              <PlanPreview template={bad} dimensions status={statusBad.status} />
              <span className="pill err">
                <CircleAlert size={15} /> {firstIssue}
              </span>
            </div>
            <ArrowRight className="lp-fix-arrow" size={26} />
            <div className="lp-fix-plan good">
              <PlanPreview template={good} dimensions status={statusGood.status} />
              <span className="pill ok">
                <CheckCircle2 size={15} /> Проходы от 60 см
              </span>
            </div>
          </div>
          <div className="lp-variants" data-reveal="card">
            <div className="lp-seg" role="tablist" aria-label="Вариант расстановки">
              {(["a", "b"] as const).map((v) => (
                <button key={v} role="tab" aria-selected={variant === v} className={variant === v ? "on" : ""} onClick={() => setVariant(v)}>
                  Вариант {v.toUpperCase()}
                </button>
              ))}
            </div>
            <div className="lp-variant-shot">
              <Still id="variant-a" className={variant === "a" ? "on" : ""} alt="Вариант A в 3D" />
              <Still id="variant-b" className={variant === "b" ? "on" : ""} alt="Вариант B в 3D" />
            </div>
            <dl>
              <div>
                <dt>Свободная площадь</dt>
                <dd>{freeArea(variant === "a" ? good : bad)}%</dd>
              </div>
              <div>
                <dt>Проходы</dt>
                <dd className={(variant === "a" ? statusGood : statusBad).errors ? "err" : "ok"}>
                  {(variant === "a" ? statusGood : statusBad).errors ? <CircleAlert size={18} /> : <Check size={18} />}
                </dd>
              </div>
            </dl>
          </div>
        </div>
      </div>
    </section>
  );
}

function Demo({ templateKey }: { templateKey?: string }) {
  const [mode, setMode] = useState<"2d" | "3d">("2d");
  const latest = useRef<RoomTemplate>(ROOMS.bedroom);
  const [plan3d, setPlan3d] = useState<PlanRoom>();
  const [status, setStatus] = useState(() => analyze(ROOMS.bedroom.room, [], ROOMS.bedroom.doors));
  const onPlan = useCallback((t: RoomTemplate) => (latest.current = t), []);
  const onStatus = useCallback((s: ReturnType<typeof analyze>) => setStatus(s), []);
  const show3d = () => {
    setPlan3d(planFromTemplate(latest.current));
    setMode("3d");
  };
  const statusText = status.issues.find((i) => i.level === "error")?.text ?? status.issues[0]?.text ?? "Столкновений нет, проходы от 60 см";
  const drive = useMemo(() => ({ kind: "inview" as const, seconds: 2.6 }), []);
  return (
    <section id="demo" className="lp-section section-dark lp-demo">
      <div className="container">
        <Heading title="Попробуй прямо" accent="здесь" center>
          Перетащи мебель, добавь предметы из каталога — и посмотри ту же комнату в 3D. Без регистрации.
        </Heading>
        <div className="lp-app" data-reveal="card">
          <div className="lp-app-bar">
            <Logo />
            <div className="lp-seg small" role="tablist" aria-label="Режим просмотра">
              <button role="tab" aria-selected={mode === "2d"} className={mode === "2d" ? "on" : ""} onClick={() => setMode("2d")}>
                2D
              </button>
              <button role="tab" aria-selected={mode === "3d"} className={mode === "3d" ? "on" : ""} onClick={show3d}>
                3D
              </button>
            </div>
            <span className={`lp-app-status ${status.errors ? "err" : status.warnings ? "warn" : "ok"}`} role="status">
              {status.errors || status.warnings ? <CircleAlert size={16} /> : <CheckCircle2 size={16} />}
              {statusText}
            </span>
          </div>
          <div className={`lp-app-body mode-${mode}`}>
            <div className="lp-app-2d" inert={mode === "3d"}>
              <DemoEditor templateKey={templateKey} onStatus={onStatus} onPlan={onPlan} />
            </div>
            {mode === "3d" && plan3d && (
              <div className="lp-app-3d">
                <BlueprintCanvas plan={plan3d} drive={drive} from={{ polar: 20, azimuth: -10 }} to={{ polar: 54, azimuth: -34 }} orbit label="Твой план в 3D" />
                <span className="drag-hint">
                  <Box size={15} /> Потяни, чтобы повернуть
                </span>
              </div>
            )}
          </div>
        </div>
        <p className="lp-demo-note">Без регистрации. Работает в браузере. План сохраняется на этом устройстве.</p>
      </div>
    </section>
  );
}

const GALLERY = [
  ["bedroom", "Спальня"],
  ["living", "Гостиная"],
  ["kids", "Детская"],
  ["office", "Кабинет"],
  ["kitchen", "Кухня"],
  ["studio", "Студия"],
] as const;

function TemplateCard({ id, name, onPick }: { id: string; name: string; onPick: () => void }) {
  const t = ROOMS[id];
  const area = Math.round((t.room.w * t.room.h) / 10000);
  return (
    <a className="lp-tpl" href="#demo" onClick={onPick} data-reveal="card">
      <div className="lp-tpl-media">
        <Still id={`tpl-${id}`} className="tpl-3d" alt={`${name}: 3D-вид шаблона`} />
        <div className="tpl-2d">
          <PlanPreview template={t} dimensions />
        </div>
      </div>
      <div className="lp-tpl-caption">
        <div>
          <h3>{name}</h3>
          <span>
            {area} м² · {(t.room.w / 100).toFixed(1).replace(".", ",")} × {(t.room.h / 100).toFixed(1).replace(".", ",")} м
          </span>
        </div>
        <span className="lp-tpl-open">
          Открыть <ArrowRight size={16} />
        </span>
      </div>
    </a>
  );
}

function Templates({ onPick }: { onPick: (key: string) => void }) {
  return (
    <section id="templates" className="lp-section section-dark lp-templates">
      <div className="container">
        <Heading title="Начни с готовой" accent="комнаты">
          Выбери шаблон, открой его в демо и настрой под себя: реальные размеры, 2D-план и 3D.
        </Heading>
        <div className="lp-tpl-grid">
          {GALLERY.map(([id, name]) => (
            <TemplateCard key={id} id={id} name={name} onPick={() => onPick(id)} />
          ))}
        </div>
      </div>
    </section>
  );
}

function Faq() {
  const [open, setOpen] = useState<number | null>(0);
  return (
    <section id="faq" className="lp-section section-dark lp-faq">
      <div className="container lp-faq-grid">
        <div>
          <Heading title="Вопросы" />
          <div className="faq-list">
            {faq.map(([question, answer], i) => (
              <div className={`faq-item ${open === i ? "open" : ""}`} key={question}>
                <h3>
                  <button
                    id={`faq-q-${i}`}
                    onClick={() => setOpen(open === i ? null : i)}
                    aria-expanded={open === i}
                    aria-controls={`faq-a-${i}`}
                  >
                    {question}
                    <Plus size={20} />
                  </button>
                </h3>
                <div className="faq-answer" id={`faq-a-${i}`} role="region" aria-labelledby={`faq-q-${i}`} aria-hidden={open !== i} inert={open !== i}>
                  <div className="faq-answer-inner">
                    <p>{answer}</p>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
        <div className="lp-guides">
          <Heading title="Руководства">
            Разбираем размеры, двери и мебель на конкретных примерах. <a href="/rukovodstva/">Все планы и инструкции →</a>
          </Heading>
          <GuideCards />
        </div>
      </div>
    </section>
  );
}

function FinalCta() {
  const drive = useMemo(() => ({ kind: "inview" as const, seconds: 5 }), []);
  return (
    <section className="lp-cta section-dark">
      <div className="container lp-cta-copy">
        <h2>
          Твоя комната. В правильных <span className="gold">размерах.</span>
        </h2>
        <p>Создай первый план за 5 минут — бесплатно.</p>
        <StartLink className="button-lg">Создать первую комнату</StartLink>
      </div>
      <BlueprintCanvas
        className="lp-cta-scene"
        plan={STUDIO_PLAN}
        drive={drive}
        from={{ polar: 36, azimuth: -10 }}
        to={{ polar: 58, azimuth: -30, zoom: 1.12 }}
        label="Студия поднимается из чертежа в 3D"
      />
    </section>
  );
}

export default function App() {
  const mainRef = useLandingMotion();
  const [scrolled, setScrolled] = useState(false);
  const [pastHero, setPastHero] = useState(false);
  const [menu, setMenu] = useState(false);
  const [modal, setModal] = useState<"editor" | null>(null);
  const [templateKey, setTemplateKey] = useState<string | undefined>();
  useEffect(() => {
    const update = () => {
      setScrolled(window.scrollY > 20);
      const hero = document.getElementById("top");
      setPastHero(!!hero && window.scrollY > hero.offsetHeight - window.innerHeight * 0.4);
    };
    update();
    window.addEventListener("scroll", update, { passive: true });
    return () => window.removeEventListener("scroll", update);
  }, []);
  useEffect(() => {
    const close = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Escape") setMenu(false);
    };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, []);
  return (
    <div className="lp">
      <a className="skip-link" href="#main">
        Перейти к содержимому
      </a>
      <header className={`site-header ${scrolled || menu ? "scrolled" : ""}`}>
        <span className="scroll-progress" aria-hidden="true" />
        <div className="container header-inner">
          <a href="#top" aria-label="RoomFit — на главную">
            <Logo />
          </a>
          <nav className="desktop-nav" aria-label="Главная навигация">
            {navigation.map(([id, label]) => (
              <a key={id} href={`#${id}`}>
                {label}
              </a>
            ))}
          </nav>
          <div className="header-actions">
            <a className="button button-outline login-button" href={`${platformUrl}/login`}>
              Войти
            </a>
            <StartLink className="header-start" />
            <button
              className="icon-button menu-toggle"
              aria-label={menu ? "Закрыть меню" : "Открыть меню"}
              aria-expanded={menu}
              aria-controls="mobile-navigation"
              onClick={() => setMenu(!menu)}
            >
              {menu ? <X /> : <Menu />}
            </button>
          </div>
        </div>
        {menu && (
          <nav className="mobile-nav" id="mobile-navigation" aria-label="Мобильная навигация">
            {navigation.map(([id, label]) => (
              <a key={id} href={`#${id}`} onClick={() => setMenu(false)}>
                {label}
                <ArrowRight size={16} />
              </a>
            ))}
            <a href={`${platformUrl}/login`} onClick={() => setMenu(false)}>
              Войти
              <ArrowRight size={16} />
            </a>
            <a href={`${platformUrl}/register`} onClick={() => setMenu(false)}>
              Начать бесплатно
              <ArrowRight size={16} />
            </a>
          </nav>
        )}
      </header>
      <main id="main" ref={mainRef} data-prerendered={import.meta.env.PROD ? "true" : undefined}>
        <Hero />
        <Why />
        <How />
        <Library />
        <Photo />
        <Check3D />
        <Demo templateKey={templateKey} />
        <Templates onPick={setTemplateKey} />
        <Faq />
        <FinalCta />
      </main>
      <footer className="site-footer">
        <div className="container footer-inner">
          <div className="footer-brand">
            <a href="#top">
              <Logo />
            </a>
            <p>Твой дом в правильных размерах.</p>
          </div>
          <nav aria-label="Навигация внизу страницы">
            <a href="#why">Возможности</a>
            <a href="#library">3D-каталог</a>
            <a href="/rukovodstva/">Планы и инструкции</a>
            <a href="/o-proekte/">О проекте</a>
            <button className="link-button" onClick={() => setModal("editor")}>
              Демо на весь экран
            </button>
          </nav>
          <div className="footer-legal">
            <span>© 2026 RoomFit</span>
            <div>
              <a href="/konfidencialnost/">Конфиденциальность</a>
              <a href="/usloviya/">Условия использования</a>
            </div>
          </div>
        </div>
      </footer>
      <div className={`lp-sticky-cta ${pastHero ? "on" : ""}`}>
        <StartLink>Создать первую комнату</StartLink>
      </div>
      {modal === "editor" && (
        <Modal title="План комнаты · демо" wide onClose={() => setModal(null)}>
          <DemoEditor templateKey={templateKey} />
        </Modal>
      )}
    </div>
  );
}
