using System;
using System.Collections.Generic;

namespace EShopSimulator.Models
{
    public class Customer
    {
        public decimal OriginalBudget { get; private set; }
        public decimal CurrentBudget { get; set; }
        public Dictionary<Item, int> Cart { get; }

        public Customer(decimal budget)
        {
            OriginalBudget = budget;
            CurrentBudget = budget;
            Cart = new Dictionary<Item, int>();
        }

        public decimal GetCartTotal()
        {
            decimal total = 0;
            foreach (var item in Cart)
            {
                total += item.Key.Price * item.Value;
            }
            return total;
        }

        public decimal GetBalance()
        {
            return CurrentBudget - GetCartTotal();
        }

        public int GetQuantityInCart(Item item)
        {
            if (Cart.ContainsKey(item))
            {
                return Cart[item];
            }
            return 0;
        }

        public void SetQuantityInCart(Item item, int quantity)
        {
            if (quantity <= 0)
            {
                if (Cart.ContainsKey(item))
                {
                    Cart.Remove(item);
                }
            }
            else
            {
                Cart[item] = quantity;
            }
        }
    }
}
