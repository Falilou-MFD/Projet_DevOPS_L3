import React, { useCallback, useEffect, useState } from 'react';
import { privateAxios } from '../api/axios';

const formatFCFA = (amount) => {
  return new Intl.NumberFormat('fr-FR', {
    style: 'currency',
    currency: 'XOF',
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  }).format(amount);
};

function Recommandation() {
  const [reco, setReco] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const fetchRecommandation = useCallback(async () => {
    try {
      const response = await privateAxios.get('/ml/recommandation/');
      setReco(response.data);
    } catch (err) {
      setError(
        'Impossible de générer une recommandation pour le moment. Réessayez plus tard.'
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchRecommandation();
  }, [fetchRecommandation]);

  if (loading) {
    return (
      <div className="card">
        <h2>Recommandation d&apos;achat</h2>
        <p>Analyse de votre profil en cours...</p>
      </div>
    );
  }

  if (error || !reco) {
    return (
      <div className="card">
        <h2 className="error-message">Erreur de recommandation</h2>
        <p>{error || 'Aucune recommandation disponible.'}</p>
      </div>
    );
  }

  const montantSuggere = parseFloat(reco.montant_suggere);
  const dureeRecommandee = parseFloat(reco.duree_recommandee);

  return (
    <div className="card recommandation-card">
      <h2>Recommandation d&apos;achat personnalisée</h2>
      <div className="reco-box">
        <p>
          Basé sur votre profil de consommation et votre type de compteur, nous vous
          suggérons un montant adapté pour votre prochain achat :
        </p>

        <div className="reco-montant">{formatFCFA(montantSuggere)}</div>

        <p>est le montant conseillé pour vous.</p>

        {dureeRecommandee > 0 && (
          <p className="reco-duree">
            Cet achat devrait durer environ <strong>{Math.round(dureeRecommandee)} jours</strong>{' '}
            d&apos;autonomie.
          </p>
        )}

        <p className="reco-message-info">{reco.message}</p>
      </div>
    </div>
  );
}

export default Recommandation;
