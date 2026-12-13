import { NewAnalysisForm } from "./NewAnalysisForm";
import { FourRsLegend } from "../../components/FourRsLegend";
import type { JobCreated, PipelineRequest } from "../../api/types";

interface Props {
  onJobStarted: (job: JobCreated, request: PipelineRequest) => void;
}

export function HomeScreen({ onJobStarted }: Props) {
  return (
    <div className="screen">
      <div className="hero">
        <span className="hero-eyebrow">✨ Score creators on the 4 Rs — not follower count</span>
        <h1 className="app-title">Match your brand with the right creators.</h1>
        <p className="app-subtitle hero-subtitle">
          Paste a Facebook page. Get a ranked, explainable shortlist of Thai TikTok creators —
          measured on Relevance, Reliability, Reach &amp; Retentiveness, and Resonance, with a
          one-line reason for every pick.
        </p>
      </div>
      <NewAnalysisForm onJobStarted={onJobStarted} />
      <div className="hero-legend">
        <FourRsLegend />
      </div>
    </div>
  );
}
