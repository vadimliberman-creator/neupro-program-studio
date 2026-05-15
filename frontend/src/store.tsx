import React, { createContext, useContext, useState } from 'react';
import type { PipelineResult } from './types';

/** Shared Deployment Lab state. The latest full pipeline result is produced in
 *  the Model Lab and consumed by the Layer Profiler and Quantization views (and,
 *  later, promoted into the Program Cockpit). */
interface StudioState {
  result: PipelineResult | null;
  setResult: (r: PipelineResult | null) => void;
  jobId: string | null;
  setJobId: (id: string | null) => void;
  promoted: boolean;
  setPromoted: (p: boolean) => void;
  selectedModelId: string | null;
  setSelectedModelId: (id: string | null) => void;
  selectedProfileId: string;
  setSelectedProfileId: (id: string) => void;
}

const StudioContext = createContext<StudioState | undefined>(undefined);

export const StudioProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [result, setResult] = useState<PipelineResult | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [promoted, setPromoted] = useState<boolean>(false);
  const [selectedModelId, setSelectedModelId] = useState<string | null>(null);
  const [selectedProfileId, setSelectedProfileId] = useState<string>('m');

  return (
    <StudioContext.Provider
      value={{
        result, setResult,
        jobId, setJobId,
        promoted, setPromoted,
        selectedModelId, setSelectedModelId,
        selectedProfileId, setSelectedProfileId,
      }}
    >
      {children}
    </StudioContext.Provider>
  );
};

export const useStudio = (): StudioState => {
  const ctx = useContext(StudioContext);
  if (!ctx) throw new Error('useStudio must be used within StudioProvider');
  return ctx;
};
