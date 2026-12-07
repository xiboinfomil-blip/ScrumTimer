export const localMeters = [
  { id: 'colors', title: 'Couleurs', description: 'Choisissez la couleur qui reflète votre état d’esprit.', choices: ['🟨 Jaune lumineux', '🟦 Bleu-vert calme', '🟧 Orange chaleureux', '⬛ Ardoise profonde', '🟥 Rouge doux'], choiceDescriptions: ['Optimiste et plein d’idées.', 'Paisible et posé.', 'Ouvert et enthousiaste.', 'Réservé ou pensif.', 'Sous tension ou intense.'] },
  { id: 'thermometer', title: 'Thermomètre', description: 'Situez votre énergie, de glaciale à brûlante.', choices: ['🧊 Épuisé', '❄️ Au ralenti', '🌤️ Tempéré', '🔥 En forme', '🌋 Survolté'], choiceDescriptions: ['Presque plus d’énergie.', 'Besoin de prendre son temps.', 'Énergie tranquille et stable.', 'Prêt à avancer.', 'Beaucoup d’énergie à canaliser.'] },
  { id: 'emoji', title: 'Baromètre emoji', description: 'Exprimez votre humeur avec un visage.', choices: ['😁 Ravi', '😌 Calme', '🤔 Pensif', '🥱 Fatigué', '😣 Stressé'], choiceDescriptions: ['Tout va bien !', 'Détendu et serein.', 'En pleine réflexion.', 'Besoin de repos.', 'Sous pression.'] },
  { id: 'volume', title: 'Volume et énergie', description: 'Donnez le niveau sonore de votre énergie.', choices: ['🔇 Muet', '🔈 Calme', '🔉 Modéré', '🔊 Énergique'], choiceDescriptions: ['Très peu d’énergie.', 'Une énergie douce.', 'Un rythme équilibré.', 'Beaucoup d’énergie.'] },
  { id: 'weather', title: 'Météo du jour', description: 'Décrivez votre journée comme une météo.', choices: ['☀️ Soleil', '☁️ Nuage', '🌧️ Pluie', '⛈️ Orage', '🌫️ Brouillard'], choiceDescriptions: ['Tout semble clair et positif.', 'Quelques préoccupations.', 'Une journée difficile.', 'Beaucoup de tension.', 'Difficile d’y voir clair.'] },
  { id: 'battery', title: 'Batterie', description: 'Indiquez votre réserve d’énergie.', choices: ['🪫 0–20 % · À plat', '🔋 21–50 % · Recharge', '🔋 51–80 % · Stable', '⚡ 81–100 % · Chargé'], choiceDescriptions: ['Besoin urgent de repos.', 'Besoin de recharger.', 'Assez d’énergie pour avancer.', 'Plein d’énergie.'] },
  { id: 'drinks', title: 'Boisson du jour', description: 'Choisissez la boisson qui correspond à votre rythme.', choices: ['☕ Espresso', '🧋 Latte glacé', '🍵 Tisane', '💧 Eau pétillante', '🥛 Tasse vide'], choiceDescriptions: ['Rapide et plein d’énergie.', 'Détendu avec un peu de peps.', 'Calme et réconfortant.', 'Léger et dynamique.', 'Besoin de refaire le plein.'] },
  { id: 'expressions', title: 'Expressions', description: 'Choisissez l’animal qui représente votre réaction.', choices: ['🐱 Serein', '🐶 Enthousiaste', '🦉 Concentré', '🐢 Au ralenti', '🙈 Débordé'], choiceDescriptions: ['Tout va tranquillement.', 'Prêt et enthousiaste.', 'Attentif à la tâche.', 'Besoin d’aller doucement.', 'Trop de choses à gérer.'] },
  { id: 'soundtrack', title: 'Bande-son du jour', description: 'Choisissez une ambiance musicale pour votre journée.', choices: ['🎧 Lo-Fi', '🎵 Pop entraînante', '🌌 Ambient', '🎸 Rock', '🎬 Musique de film'], choiceDescriptions: ['Calme et concentré.', 'Joyeux et motivé.', 'Posé et rêveur.', 'Intense et énergique.', 'Une journée pleine de rebondissements.'] },
  { id: 'traffic', title: 'Feu tricolore', description: 'Signalez si vous êtes prêt, distrait ou bloqué.', choices: ['🟢 Prêt', '🟡 Attention', '🔴 Bloqué'], choiceDescriptions: ['Tout roule, prêt à avancer.', 'Un point demande de l’attention.', 'Un obstacle empêche d’avancer.'] },
  { id: 'plate', title: 'Charge de travail', description: 'Montrez à quel point votre assiette est remplie.', choices: ['🍽️ Légère', '🥗 Équilibrée', '🍝 Bien remplie', '🍱 Débordante'], choiceDescriptions: ['De la place pour en faire plus.', 'Une charge gérable.', 'Beaucoup à faire.', 'Trop de choses à gérer.'] },
  { id: 'mindset', title: 'État d’esprit', description: 'Partagez votre posture pour la réunion.', choices: ['🧭 Explorateur', '🛍️ Acheteur', '🏖️ Vacancier', '🔒 Prisonnier'], choiceDescriptions: ['Curieux de découvrir.', 'À la recherche d’une solution.', 'Présent pour écouter tranquillement.', 'Présent par obligation.'] },
  { id: 'rose', title: 'Rose, épine et bourgeon', description: 'Partagez une réussite, une difficulté ou une perspective.', choices: ['🌹 Réussite', '🌵 Difficulté', '🌱 Perspective'], choiceDescriptions: ['Un succès à partager.', 'Un obstacle rencontré.', 'Une possibilité à venir.'], text: true },
] as const;

export type LocalMeterId = typeof localMeters[number]['id'];
export type LocalMeterPreference = 'none' | 'original' | 'random' | LocalMeterId;
export type LocalAnswer = { choice: number; text: string; notes?: string[] };
export type LocalMeterData = { preference: LocalMeterPreference; day: string; meter: LocalMeterId | null; answers: Record<string, LocalAnswer>; automatic?: true };

export function isPreference(value: unknown): value is LocalMeterPreference {
  return value === 'none' || value === 'original' || value === 'random' || localMeters.some(meter => meter.id === value);
}

export function localDay(now = new Date()): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Indian/Mauritius', year: 'numeric', month: '2-digit', day: '2-digit' }).format(now);
}

export function chooseLocalMeter(preference: LocalMeterPreference, teamId: string, day: string): LocalMeterId | null {
  if (preference === 'none' || preference === 'original') return null;
  if (preference !== 'random') return preference;
  let hash = 2166136261;
  for (const char of `${teamId}:${day}`) hash = Math.imul(hash ^ char.charCodeAt(0), 16777619);
  return localMeters[(hash >>> 0) % localMeters.length].id;
}

export function drawActivity(data: LocalMeterData, preserve: boolean, random = Math.random): LocalMeterData {
  if (data.automatic || preserve || Object.keys(data.answers).length) return data;
  const choices = [...localMeters.map(meter => meter.id), 'original' as const];
  const selected = choices[Math.floor(random() * choices.length)];
  return { ...data, preference: selected === 'original' ? 'original' : 'random', meter: selected === 'original' ? null : selected, answers: {}, automatic: true };
}

export function describeLocalAnswer(meter: { id: string; choices: readonly string[] }, answer: LocalAnswer): string {
  if (meter.id === 'rose' && answer.notes) {
    const notes = answer.notes.flatMap((note, index) => note.trim() ? [`${meter.choices[index]} — ${note}`] : []);
    if (notes.length) return notes.join(' · ');
  }
  return `${meter.choices[answer.choice]}${answer.text ? ` — ${answer.text}` : ''}`;
}

export function normalizeLocalMeters(value: unknown, teamId: string, day = localDay()): LocalMeterData {
  const saved = value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : {};
  const preference = isPreference(saved.preference) ? saved.preference : 'none';
  const savedMeter = localMeters.find(item => item.id === saved.meter);
  const meter = preference === 'random' && saved.day === day && savedMeter
    ? savedMeter.id : chooseLocalMeter(preference, teamId, day);
  const definition = localMeters.find(item => item.id === meter);
  const answers: Record<string, LocalAnswer> = Object.create(null);
  if (saved.day === day && saved.meter === meter && definition && saved.answers && typeof saved.answers === 'object' && !Array.isArray(saved.answers)) {
    for (const [id, raw] of Object.entries(saved.answers).slice(0, 100)) {
      if (!id || id.length > 100 || !raw || typeof raw !== 'object') continue;
      const answer = raw as Record<string, unknown>;
      if (typeof answer.choice === 'number' && Number.isInteger(answer.choice) && answer.choice >= 0 && answer.choice < definition.choices.length && typeof answer.text === 'string' && answer.text.length <= 160) {
        const notes = definition.id === 'rose' && Array.isArray(answer.notes) && answer.notes.length === definition.choices.length && answer.notes.every(note => typeof note === 'string' && note.length <= 160) ? answer.notes : undefined;
        answers[id] = { choice: answer.choice, text: answer.text, ...(notes ? { notes } : {}) };
      }
    }
  }
  const automatic = saved.automatic === true && saved.day === day
    && ((preference === 'original' && saved.meter === null) || (preference === 'random' && savedMeter));
  return { preference, day, meter, answers, ...(automatic ? { automatic: true } : {}) };
}
