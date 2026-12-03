'use client';

import { useLocalMeter } from '@/hooks/meeting/use-local-meter';
import { describeLocalAnswer, localMeters } from '@/lib/mood/local-meters';
import { useTeam } from '@/providers/team-provider';
import { localMeterTone } from '@/components/ui/styles';

export function LocalMeterResults({ speakerId }: { speakerId: string | null }) {
  const { activeTeamId, state } = useTeam();
  const { data, unavailable } = useLocalMeter(activeTeamId);
  const meter = localMeters.find(item => item.id === data?.meter);
  if (!data || !meter) return null;
  const speaker = speakerId ? data.answers[speakerId] : undefined;
  const people = state.roster.filter(person => person.present && data.answers[person.id]);
  const description = speaker ? describeLocalAnswer(meter, speaker) : '';
  return <div className="border-t border-current/10 px-3 py-2 text-sm" data-testid="local-meter-results">
    <p className="mb-1 text-xs font-bold">{meter.title}</p>
    {speaker ? <div data-activity-meter={meter.id} className={`flex min-w-0 items-center gap-2 rounded-lg border border-current/10 px-3 py-2 text-ink ${localMeterTone(meter.id, speaker.choice)}`}>
      <span aria-hidden="true" className="shrink-0 text-2xl leading-none">{meter.choices[speaker.choice].split(' ')[0]}</span>
      <p className="min-w-0 break-words text-sm font-semibold">{meter.id === 'rose' ? description : description.slice(description.indexOf(' ') + 1)}</p>
    </div> : <p className="text-xs text-muted">Aucune réponse pour ce passage.</p>}
    <details className="mt-1">
      <summary className="min-h-11 cursor-pointer py-3 text-xs font-semibold text-brand focus-visible:outline-2 focus-visible:outline-brand">Réponses de l’équipe ({people.length})</summary>
      <ul className="max-h-36 space-y-1 overflow-y-auto text-xs">{people.map(person => {
        const answer = data.answers[person.id];
        return <li key={person.id} className="break-words"><strong>{person.name}</strong> · {describeLocalAnswer(meter, answer)}</li>;
      })}</ul>
    </details>
    {unavailable && <p role="alert" className="text-xs text-amber-900">Réponses en mémoire seulement : stockage indisponible.</p>}
  </div>;
}
