import { client } from "./client";
import type { JobRequirements, JobListing } from "../types/job";

export const jobsApi = {
  analyze: (description: string) =>
    client.post<{ job: JobRequirements }>("/api/v1/job/analyze", { description }).then((r) => r.data.job),

  list: (limit = 100) => client.get<{ jobs: JobListing[] }>("/api/v1/jobs", { params: { limit } }).then((r) => r.data.jobs),

  get: (jobId: string) => client.get<JobListing>(`/api/v1/jobs/${jobId}`).then((r) => r.data),

  create: (payload: { title: string; description: string; company?: string; location?: string; employment_type?: string; experience_required?: number }) =>
    client
      .post<{ job_id: string; title: string; company: string | null; parsed: JobRequirements }>("/api/v1/recruiter/jobs", payload)
      .then((r) => r.data),
};
