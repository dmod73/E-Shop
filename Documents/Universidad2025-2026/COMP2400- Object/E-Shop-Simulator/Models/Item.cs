using System;

namespace EShopSimulator.Models
{
    public class Item
    {
        public string Name { get; set; }
        public string Description { get; set; }
        public decimal Price { get; set; }
        public int Rating { get; set; }
        public DateTime Date { get; set; }

        public Item(string name, string description, decimal price, int rating, DateTime date)
        {
            Name = name;
            Description = description;
            Price = price;
            Rating = rating;
            Date = date;
        }

        public override string ToString()
        {
            return $"{Name} - {Price:C}";
        }
    }
}
