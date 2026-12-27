import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import * as prefsApi from "../api/preferences";
import { useToast } from "../contexts/ToastContext.jsx";

const BUDGET_PRESETS = [150, 250, 400, 700];

/**
 * Hoi so thich ban dau (GR2 lan 5): hang yeu thich, size, ngan sach.
 * He goi y dung thong tin nay cho user chua co lich su, va de loc goi y theo size / ngan sach.
 */
const Onboarding = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const toast = useToast();
  const welcome = Boolean(location.state?.welcome);

  const [options, setOptions] = useState({ brands: [], shoeSizes: [], apparelSizes: [] });
  const [brands, setBrands] = useState(() => new Set());
  const [shoeSize, setShoeSize] = useState(null);
  const [apparelSize, setApparelSize] = useState(null);
  const [budget, setBudget] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    prefsApi
      .getMyPreferences()
      .then(({ data }) => {
        setOptions(data.options);
        if (data.data) {
          setBrands(new Set(data.data.brands || []));
          setShoeSize(data.data.shoe_size);
          setApparelSize(data.data.apparel_size);
          setBudget(data.data.budget_max ? String(Math.round(Number(data.data.budget_max))) : "");
        }
      })
      .catch(() => toast.error("Could not load preferences"))
      .finally(() => setLoading(false));
    // toast doi tham chieu moi lan ToastContext render; chi tai so thich mot lan khi mo trang.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const toggleBrand = (brand) =>
    setBrands((prev) => {
      const next = new Set(prev);
      if (next.has(brand)) next.delete(brand);
      else if (next.size < 10) next.add(brand);
      return next;
    });

  const save = async () => {
    setSaving(true);
    try {
      await prefsApi.saveMyPreferences({
        brands: [...brands],
        shoe_size: shoeSize,
        apparel_size: apparelSize,
        budget_max: budget === "" ? null : Number(budget),
      });
      toast.success("Preferences saved — your recommendations are updated");
      navigate("/", { replace: true });
    } catch (e) {
      toast.error(e?.response?.data?.message || e.message);
    } finally {
      setSaving(false);
    }
  };

  const chip = (active) =>
    `px-3 py-1.5 rounded-full text-sm border transition ${
      active ? "border-ink bg-ink text-white" : "border-slate-200 bg-white hover:border-slate-400"
    }`;

  if (loading) return <div className="skeleton h-96 max-w-3xl mx-auto rounded-xl" />;

  return (
    <div className="max-w-3xl mx-auto card space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-ink">
          {welcome ? "Welcome! Tell us what you like" : "Your preferences"}
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          We use this to recommend sneakers in your size and budget before you have browsed anything.
        </p>
      </div>

      <section>
        <div className="label">Favorite brands (up to 10)</div>
        <div className="flex flex-wrap gap-2">
          {options.brands.map((b) => (
            <button key={b.brand} type="button" className={chip(brands.has(b.brand))} onClick={() => toggleBrand(b.brand)}>
              {b.brand}
            </button>
          ))}
        </div>
      </section>

      <section>
        <div className="label">Shoe size (EU)</div>
        <div className="flex flex-wrap gap-2">
          {options.shoeSizes.map((s) => (
            <button key={s} type="button" className={chip(shoeSize === s)} onClick={() => setShoeSize(shoeSize === s ? null : s)}>
              {s}
            </button>
          ))}
        </div>
      </section>

      <section>
        <div className="label">Apparel size</div>
        <div className="flex flex-wrap gap-2">
          {options.apparelSizes.map((s) => (
            <button key={s} type="button" className={chip(apparelSize === s)} onClick={() => setApparelSize(apparelSize === s ? null : s)}>
              {s}
            </button>
          ))}
        </div>
      </section>

      <section>
        <div className="label">Max budget per item (USD)</div>
        <div className="flex flex-wrap items-center gap-2">
          {BUDGET_PRESETS.map((v) => (
            <button key={v} type="button" className={chip(budget === String(v))} onClick={() => setBudget(String(v))}>
              ${v}
            </button>
          ))}
          <button type="button" className={chip(budget === "")} onClick={() => setBudget("")}>
            No limit
          </button>
          <input
            className="input w-32"
            type="number"
            min="20"
            max="5000"
            placeholder="Custom"
            value={budget}
            onChange={(e) => setBudget(e.target.value)}
          />
        </div>
      </section>

      <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
        <button type="button" className="btn-secondary" onClick={() => navigate("/", { replace: true })}>
          {welcome ? "Skip for now" : "Cancel"}
        </button>
        <button type="button" className="btn-primary" disabled={saving} onClick={save}>
          {saving ? "Saving..." : "Save preferences"}
        </button>
      </div>
    </div>
  );
};

export default Onboarding;
