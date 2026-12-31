import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { privateAxios } from '../api/axios';
import Simulation from './Simulation';

jest.mock('../api/axios', () => ({
  privateAxios: {
    post: jest.fn(),
  },
}));

const resultatSimulation = {
  montant_saisi: 50000,
  kwh_total_obtenus: 354.619,
  taux_tva: 18,
  repartition: {
    montant_saisi_valide: 50000,
    redevance: 463,
    taxe_communale: 462,
    tva: 7486.02,
    achat_energie_ht_total: 41588.98,
  },
  tranches_details: [
    {
      tranche_nom: 'T1 (0-150 kWh)',
      kwh_dans_tranche: 150,
      cout_ht_tranche: 13650,
      prix_unitaire_kwh: 91,
    },
    {
      tranche_nom: 'T2 (150-350 kWh)',
      kwh_dans_tranche: 200,
      cout_ht_tranche: 27200,
      prix_unitaire_kwh: 136,
    },
    {
      tranche_nom: 'T3 (> 350 kWh)',
      kwh_dans_tranche: 4.619,
      cout_ht_tranche: 738.98,
      prix_unitaire_kwh: 160,
    },
  ],
};

const remplirEtSoumettre = (montant) => {
  const input = screen.getByPlaceholderText(/Montant en FCFA/i);
  fireEvent.change(input, { target: { value: montant } });
  fireEvent.click(screen.getByRole('button', { name: /Simuler l'Achat/i }));
  return input;
};

describe('Simulation', () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it('affiche les kWh obtenus, la TVA et les tranches renvoyées par l’API', async () => {
    privateAxios.post.mockResolvedValueOnce({ data: resultatSimulation });

    render(<Simulation />);
    remplirEtSoumettre('50000');

    expect(privateAxios.post).toHaveBeenCalledWith('/simulation/', {
      montant_fcfa: 50000,
    });
    expect(await screen.findByText('354,62 kWh')).toBeInTheDocument();
    expect(screen.getByText(/TVA \(18%\)/)).toBeInTheDocument();
    expect(screen.getByText('T1 (0-150 kWh)')).toBeInTheDocument();
    expect(screen.getByText('T3 (> 350 kWh)')).toBeInTheDocument();
  });

  it('affiche le message d’erreur renvoyé par le backend', async () => {
    privateAxios.post.mockRejectedValueOnce({
      response: {
        data: { error: 'Le montant est insuffisant pour couvrir les frais fixes.' },
      },
    });

    render(<Simulation />);
    remplirEtSoumettre('900');

    expect(
      await screen.findByText(
        'Le montant est insuffisant pour couvrir les frais fixes.'
      )
    ).toBeInTheDocument();
    await waitFor(() => expect(privateAxios.post).toHaveBeenCalledTimes(1));
  });

  it('refuse un montant inférieur à 100 F CFA sans appeler l’API', async () => {
    render(<Simulation />);
    const input = screen.getByPlaceholderText(/Montant en FCFA/i);
    expect(input).toHaveAttribute('min', '100');

    fireEvent.change(input, { target: { value: '50' } });
    fireEvent.submit(input.closest('form'));

    expect(
      await screen.findByText('Le montant minimum est de 100 F CFA.')
    ).toBeInTheDocument();
    expect(privateAxios.post).not.toHaveBeenCalled();
  });
});
