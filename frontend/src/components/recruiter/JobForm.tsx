import { useState, type FormEvent } from "react";
import { Button } from "../ui/Button";
import { Input } from "../ui/Input";
import { getApiErrorMessage } from "../../api/client";
import { jobsApi } from "../../api/jobs";

const EMPLOYMENT_TYPES = ["", "Full-time", "Part-time", "Contract", "Internship"];

export function JobForm({ onCreated }: { onCreated: (jobId: string) => void }) {
  const [title, setTitle] = useState("");
  const [company, setCompany] = useState("");
  const [location, setLocation] = useState("");
  const [employmentType, setEmploymentType] = useState("");
  const [experience, setExperience] = useState("");
  const [description, setDescription] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setIsLoading(true);
    try {
      const result = await jobsApi.create({
        title: title.trim(),
        description,
        company: company.trim() || undefined,
        location: location.trim() || undefined,
        employment_type: employmentType || undefined,
        experience_required: experience === "" ? undefined : Number(experience),
      });
      onCreated(result.job_id);
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setIsLoading(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4">
      <Input label="Job title" id="job-title" required minLength={2} maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Java Backend Engineer" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Input label="Company (defaults to your company)" id="job-company" value={company} onChange={(e) => setCompany(e.target.value)} />
        <Input label="Location" id="job-location" value={location} onChange={(e) => setLocation(e.target.value)} placeholder="e.g. Pune / Remote" />
        <div>
          <label htmlFor="job-type" className="mb-1.5 block text-sm font-medium text-slate-700">
            Employment type
          </label>
          <select id="job-type" value={employmentType} onChange={(e) => setEmploymentType(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-brand-500">
            {EMPLOYMENT_TYPES.map((t) => (
              <option key={t} value={t}>
                {t || "Not specified"}
              </option>
            ))}
          </select>
        </div>
        <Input label="Years of experience required" id="job-exp" type="number" min={0} max={60} value={experience} onChange={(e) => setExperience(e.target.value)} />
      </div>
      <div>
        <label className="mb-1.5 block text-sm font-medium text-slate-700">Job description</label>
        <textarea
          required
          minLength={20}
          rows={12}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder={"Paste the full job description here.\n\nInclude a Required Skills section, Preferred Skills section, and experience requirement for best results."}
          className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-brand-500"
        />
      </div>
      {error && <p className="text-sm text-red-600">{error}</p>}
      <Button type="submit" isLoading={isLoading} className="self-start">
        Create job
      </Button>
    </form>
  );
}
