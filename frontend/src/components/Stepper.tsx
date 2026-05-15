import React from 'react';
import { Check, Loader2, Circle } from 'lucide-react';
import './Stepper.css';

export interface Step {
  key: string;
  label: string;
  /** substring matched against the backend's `phase` string */
  match: string;
}

interface StepperProps {
  steps: Step[];
  phase: string;
  status: 'queued' | 'running' | 'done' | 'error';
}

/** Horizontal pipeline stepper driven by the backend job's `phase` string. */
const Stepper: React.FC<StepperProps> = ({ steps, phase, status }) => {
  const activeIdx = steps.findIndex((s) =>
    phase.toLowerCase().includes(s.match.toLowerCase()),
  );
  const allDone = status === 'done';

  return (
    <div className="stepper">
      {steps.map((step, i) => {
        let state: 'done' | 'active' | 'pending' | 'error' = 'pending';
        if (allDone) state = 'done';
        else if (status === 'error' && i === activeIdx) state = 'error';
        else if (activeIdx === -1) state = 'pending';
        else if (i < activeIdx) state = 'done';
        else if (i === activeIdx) state = 'active';

        return (
          <React.Fragment key={step.key}>
            <div className={`stepper-step stepper-${state}`}>
              <span className="stepper-icon">
                {state === 'done' && <Check size={13} />}
                {state === 'active' && <Loader2 size={13} className="stepper-spin" />}
                {state === 'error' && '!'}
                {state === 'pending' && <Circle size={9} />}
              </span>
              <span className="stepper-label">{step.label}</span>
            </div>
            {i < steps.length - 1 && (
              <div className={`stepper-line ${i < activeIdx || allDone ? 'stepper-line-done' : ''}`} />
            )}
          </React.Fragment>
        );
      })}
    </div>
  );
};

export default Stepper;
